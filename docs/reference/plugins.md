# Plugins and portability

`plugins/` is **not tracked** — it holds third-party GPL binaries that a package
manager reproduces in seconds, and tracking it would add hundreds of MB for no
benefit.

It is structured deliberately:

```
plugins/
├── <name>.lv2        one bundle per plugin family the manifest and the configs
│                     need (`plugins assemble` copies them), at the top level
│                     where LV2_PATH looks
└── archive/          everything else — off the path, ignored by lilv
```

**`LV2_PATH` is set to `plugins/` and nothing else** — no `/usr/lib/lv2`
fallback. That is the whole point: a missing or renamed plugin now fails loudly
at startup instead of silently resolving against the system copy and hiding the
fact that the rig is not actually self-contained.

**`sushi-rig up` checks first** (#188). Sushi given a chain it cannot build
quits with only `Failed to load tracks from the Json config file`, naming no
plugin. So before it starts anything, `up` reads which plugins the rig loads
and whether a bundle in `plugins/` declares each, and whether the binary each
names (its `lv2:binary`) is a file: a bundle copied with `cp -r`, its binary a
link to nothing, is a refusal too. It reads the bundles' `manifest.ttl`,
without lilv, in a fraction of a second. What that leaves unseen is asked of
lilv as well, where lilv can be loaded, so a manifest the reader cannot parse
does not stop a rig Sushi would load; where lilv cannot be loaded and a bundle
could not be read, what is unseen may be in it, so `up` warns of it and
starts. If anything is missing or broken it starts nothing, names every one,
says where each is instead (installed in `/usr/lib/lv2` or the multiarch
folder, in `~/.lv2`, built by a script here, or nowhere) or what is wrong
with its bundle, gives the commands that fix it in the order to run them, and
exits 1:

```
synth-lead was not started: 1 plugin(s) it loads are not in /home/you/Sushi/plugins, the only folder Sushi loads plugins from (LV2_PATH), so Sushi would quit at startup saying only "Failed to load tracks from the Json config file":
  http://calf.sourceforge.net/plugins/EnvelopeFilter: installed in /usr/lib/x86_64-linux-gnu/lv2, which `sushi-rig plugins add` copies from
Nothing was started. To fix it, run this, then start the rig again:
  sushi-rig plugins add
```

The commands are the ones that work: a broken bundle is removed first
(`rm -r`), since `plugins add` leaves a bundle that is there alone; a
plugin built here is built next, since `add` copies nothing while anything
it requires is missing. And `add` requires every plugin the manifest and
the configs name, not only this rig's, so the refusal dry-runs it: what it
would still miss and this rig does not load (the neural amp, carried by
hand; a plugin built for another rig) is waived by name in the command, with
a line saying why.

The agent says the same, for a start from the web UI, and refuses before
touching the running rig for a rig switch (the picker's **Switch to**, the
stage's dropdown, a Program Change), a revert or a channel's load from another rig
(`409`, code `plugins_missing`; a revert or a load writes nothing), and a
restart (it stops nothing, the running rig plays on). The amp is the
exception: Carla loads it, not Sushi, so a missing amp is a warning (the rig
plays dry, as when Carla exits), asked for exactly when an amp will start
(`amp.prepare`'s rule: an `_amp` with a model, or `--amp-model` with none),
and never a refusal. `plugins check` is still the whole check: every URI
the manifest lists, and every link in `plugins/`.

`plugin-manifest.txt` means **every LV2 URI this rig can load**, one a line
(`grep -c . plugin-manifest.txt` counts them), and it must include every
plugin a config in `config/` uses; `sushi-rig plugins check` fails if one is
missing. Since Sushi addresses
plugins by URI and never by path, that manifest plus those bundles is the whole
dependency set.

`plugins/archive/manifest.ttl` is an LV2 manifest that declares nothing: a
single comment line. `archive/` sits inside a directory on `LV2_PATH`, and lilv
probes every subdirectory there for one; without it, every startup logs a
spurious "failed to open .../archive/manifest.ttl". A zero-byte file used to do
the job, but with serd 0.32 (Ubuntu 24.04) lilv logs "Error loading file" for
it on every startup, while a comment-only file parses cleanly and stays quiet —
which keeps a real plugin-loading error visible instead of buried in known
noise.

To rebuild `plugins/` from distro packages and the plugins built here
(Rubber Band 4.0, [below](#rubber-band-40-built-for-the-octave),
string-machine chorus, [below](#string-machine-chorus-built-for-the-string-machine),
and bluesbreaker and GlitchShifter, [below](#bluesbreaker-glitchshifter-and-the-triple-chorus-the-alternatives)),
and to prove it is self-contained:

```bash
scripts/build-rubberband4.sh ~/rubberband-4.0.0/lv2
scripts/build-string-machine-chorus.sh ~/string-machine-chorus/lv2
scripts/build-bluesbreaker.sh ~/bluesbreaker/lv2
scripts/build-glitchshifter.sh ~/glitchshifter/lv2
sushi-rig plugins assemble --from ~/rubberband-4.0.0/lv2 --from ~/string-machine-chorus/lv2 \
    --from ~/bluesbreaker/lv2 --from ~/glitchshifter/lv2 \
    --from /usr/lib/lv2 --from /usr/lib/x86_64-linux-gnu/lv2 --to plugins \
    --waive http://github.com/mikeoliphant/neural-amp-modeler-lv2
sushi-rig plugins check --waive http://github.com/mikeoliphant/neural-amp-modeler-lv2
                                   # every other URI resolves with LV2_PATH = plugins/ alone
```

`--from` replaces the default folders, so the system's are named too: drop
`--from /usr/lib/x86_64-linux-gnu/lv2` where that folder does not exist
(`assemble` refuses a `--from` that is not there), as in CI's image.

The waiver is the right answer, not a workaround. The neural amp's URI is
required, and no distro packages it, so `/usr/lib/lv2` has no provider and a bare
`assemble` refuses — correctly. NAM is the one component you must carry by hand
(build it from `mikeoliphant/neural-amp-modeler-lv2`). Waiving it by name makes
`assemble` and `check` report it on every run, so that fact is something the tool
says out loud rather than something you have to remember.

**Where bundles are taken from.** Without `--from`, `assemble` and `add` search
`/usr/lib/lv2` and then the multiarch folder `/usr/lib/<triplet>/lv2`
(`/usr/lib/x86_64-linux-gnu/lv2` on a 64-bit PC), each where it exists. Debian
and Ubuntu install some LV2 packages into the second: on the owner's laptop
(Ubuntu, 2026-11-19) `calf-plugins` put `calf.lv2` there, and `add`, which
then searched `/usr/lib/lv2` alone, found no Calf, copied nothing, and
synth-lead failed inside Sushi (#188). The triplet is the one Python was built
for (`sysconfig`'s `MULTIARCH`); without one, the `/usr/lib/*-linux-gnu/lv2`
that exist are searched, this machine's architecture's only when it has one.
The folders are searched as an `LV2_PATH` is: for a URI two bundles declare,
lilv takes the higher `lv2:minorVersion`, and between equal versions the
earlier folder, so the same bundle in both is copied once, from
`/usr/lib/lv2`. Two bundles of one name that each provide something the rig
needs (an old copy left beside a new one) are refused, naming both, since
`plugins/` is flat. `--from` replaces the defaults: name every folder to
search. When a required URI is missing, the refusal says where it is instead:
in another standard LV2 folder (`~/.lv2`, `/usr/local/lib/lv2`, the multiarch
folder when `--from` left it out), with the `--from`s that would take it from
there; built by a script here, with the script; or in no folder at all, to
install its package.

`assemble` copies exactly the bundles the rig needs and nothing else, and fails
without copying if any required URI has no provider, listing all of them. "Needed"
is the manifest **plus every plugin the configs in `config/` use**, because the
manifest can fall behind them; both commands say which URIs it is missing. A URI the
packages cannot provide can be accepted by name with `--waive URI`, and is
reported on every run. `ci/Dockerfile` does this inside a container with a real
Sushi, so the whole test suite can run without the rig machine.

`assemble` builds the new folder beside `plugins/` and renames it into place
only once every bundle is copied and every link in it leads to a file, so a
copy that fails leaves `plugins/` as it was, `--replace` or not. The swap is
two renames (the old folder aside to `.plugins.previous`, the new one in);
should a run die between them, the next puts the old folder back before
anything else, and never deletes it while `plugins/` is missing. A link is
pointed where it led from the package: into the copy of whichever bundle it
led into, if that bundle is copied too, and at the file by its absolute path
otherwise. One that leads nowhere, or round in a loop, is refused, naming the
bundle and the link. `plugins add` does the same for the bundles a
`plugins/` lacks, leaving everything already in it alone (#177). `check`
also fails a `plugins/` with a link that leads nowhere (`archive/` aside) or
a required plugin whose `lv2:binary` is not a file: lilv reads only the
Turtle, so neither shows otherwise.

## Rubber Band 4.0, built for the octave

The octave pedal (`config/rigs/electric-octave.yaml`, #164) is Rubber Band
4.0's Live shifter, `http://breakfastquay.com/rdf/lv2-rubberband#livemono`.
Ubuntu 24.04 packages Rubber Band 3.3.0 (`rubberband-lv2`), which has no Live
shifter, so 4.0.0 is built from source by `scripts/build-rubberband4.sh`, from
the tag `v4.0.0` of breakfastquay/rubberband, which must be the commit
`1d95888bec3ae0a17c0c4af791810d5a63f6bc35` or the script refuses to build it.
The same script builds it in CI's image (`ci/Dockerfile`).

Measured under Sushi 1.3.0 with the built bundle (`tool/tests/test_octave.py`,
2026-11-17, in a container, not on the rig): an octave up and down within
0.01 cent on notes from E2 to A4, finite throughout; the octave comes out
3,202 samples (66.7 ms) after the note. Sushi reads a plugin's latency port
and does not compensate for it. **Its own Wet-Dry Mix is not a blend**: the
plugin delays its dry signal to line up with the shifted one, so at Mix 1,
the dry alone, the guitar comes out 2,144 samples (44.7 ms) late. That is why
`electric-octave` puts the octave on a second channel from the same input
and blends with the channel's level ([The rig file](rig-file.md)), keeping
the board on time and the octave behind it, as electric-octave-up's
gx_detune_ was (about 65 ms; the plugin was removed by #423).

**On the rig machine**, once, and again whenever `plugins/` is rebuilt:

```bash
sudo apt install git meson ninja-build g++ pkg-config libfftw3-dev libsamplerate0-dev lv2-dev
cd ~/Sushi
sushi-rig down
scripts/build-rubberband4.sh ~/Sushi/plugins
sushi-rig plugins check
(cd tool && .venv/bin/python -m pytest tests/test_octave.py -rs)
sushi-rig up --rig electric-octave
```

In order:

- `down` stops a running rig, so no Sushi has the old bundle loaded and the
  check two steps on can start Sushis of its own: each render starts one, on
  the gRPC port a running rig's Sushi holds, and one of the two aborts. With
  no rig running it says so and does nothing.
- The script builds in a temporary folder (under a minute, with network to
  github.com) and replaces `plugins/rubberband.lv2` with 4.0.0's. Everything
  else in `plugins/`, the amp included, is left alone.
- `plugins check` fails if the Live shifter does not resolve from `plugins/`.
- The tests render the octave under this machine's Sushi and print, at the
  end, each note's error in cents and the octave's lag. They need numpy
  (the `audio` extra, [Environment](environment.md)). Until the build has
  run, the first of them fails saying to run it; the fast suite
  (`-m "not slow"`) does not include them, so pulling this before building
  leaves it green.
- `up --rig electric-octave` starts the octave's rig. Starting it from the
  web UI's rig list does the same; `sushi-rig restart` would only bring back
  what was running before `down`.

**The URI clash.** Ubuntu's 3.3.0 bundle and 4.0.0's are both called
`rubberband.lv2` and both declare `#mono`, `#stereo`, `#r3mono` and
`#r3stereo` (4.0.0 adds `#livemono` and `#livestereo`). Exactly one is what
Sushi sees: `plugins/` is flat, so it holds one `rubberband.lv2`, and Sushi
reads `plugins/` alone. That one must be 4.0.0's: `plugins check` fails
without the Live shifter, which the manifest lists, and
`tool/tests/test_octave.py` checks every Rubber Band URI resolves to the
pinned build (the `BUILT-FROM` file the script leaves in the bundle). The
system's own `/usr/lib/lv2` keeps 3.3.0 if it is installed, which is what
`lv2ls` and lilv's default path see; the script installs nothing outside the
folder it is given. When `assemble` reads both trees, lilv takes the higher
`lv2:minorVersion` for each URI (4.0.0 declares 6, 3.3.0 declares 4) and
ignores the older bundle whichever comes first on the path (checked with lilv
0.24.22, 2026-11-17); a split between the two would be refused as two
bundles of one name.

What the build links at run time is `libfftw3.so.3` and `libsamplerate.so.0`
(`libfftw3-double3` and `libsamplerate0`, which the `-dev` packages bring);
Rubber Band itself is in the bundle, statically. A side effect: 4.0.0 fixes
3.3.0's R3 URIs ("Fix incorrect URIs in LV2 plugins"), so `#r3mono` and
`#r3stereo`, which 3.3.0 lists and cannot instantiate
(`tool/spikes/plugin_research/README.md`), now load: `#r3mono` rendered
under Sushi 1.3.0 from the built bundle, 2026-11-17. Neither is in the
manifest now, nor is `#stereo`: no rig used them, and Sonny took them off on
26 Dec (#437). The bundle still declares all six; `#livemono` is the one the
rigs play, and `#mono` the one the UI's tests stand in with.

## string-machine chorus, built for the string machine

The string-machine rig (`config/rigs/string-machine.yaml`, #177) runs
string-machine chorus, `http://jpcima.sdf1.org/lv2/string-machine-chorus`, on
each of its channels: the Solina-style ensemble out of jpcima's string-machine
synth, one input and two outputs (`plugin-ports.txt` says `1 2`). No
distribution packages it, so `scripts/build-string-machine-chorus.sh` builds
it: string-machine at commit `7050cb1516fbaf5aaaa2c6cc9999fe5ac100d746` and
DPF at `f24e5317cd7b57c8ab36b0987ec29a5579cd5dd2`, the commit that
string-machine commit records for it, both fetched by commit and checked. Only
the plugin's DSP is compiled, with g++ and the flags #166 measured it with
(`tool/spikes/synth_research/build_extras.sh`); its own Makefile would also
build an OpenGL interface the rig cannot show. The bundle links nothing but
the C++ runtime, and gets a `BUILT-FROM` file as Rubber Band's does. The same
script builds it in CI's image. Licences: the repository is BSL-1.0, the
chorus plugin GPL-2.0-or-later, DPF ISC.

The rig needs four packaged plugins that `plugins/` did not hold before:
Calf's Envelope Filter (`calf-plugins`, whose `calf.lv2` bundle holds all of
Calf), abGate (`abgate`), and GxBigMuffPi and GxZita_rev1-Stereo
(`guitarix-lv2`, already installed). The synth-lead rig
(`config/rigs/synth-lead.yaml`) used the first and the third, and GxEchoCat
(#165). GxBigMuffPi has since left the manifest (#437).

Measured under Sushi 1.3.0 here (2026-11-18, offline, in a container, not on
the rig): the chorus treats a chord exactly as the sum of its strings (a
residual under -100 dB, `tests/test_string_machine.py`) and costs 1.4 to
2.3 % of a core per channel; the string machine's `strings` channel answers
a 500 Hz burst 169 samples (3.5 ms) late, its `octave` 3,376 (70 ms).
Calf's Envelope Filter has two atom ports, for MIDI and Calf's own
messages, both `lv2:connectionOptional`; `probe` no longer counts an optional
one against a plugin (`probe.is_config_drivable`, review of PR #186), and
Sushi sets every one of its controls (`tests/test_synth_lead.py`). Its
profile hides its Input and Output Gain, linear from 1/64 to 64, behind a
bounded Level.

**On the rig machine**, once, and again whenever `plugins/` is rebuilt. Each
line runs only if the one before it worked (`&&`), so the first that fails
stops the rest, with its own message as the last thing on the screen:

```bash
sudo apt install git gcc g++ calf-plugins abgate guitarix-lv2 &&
cd ~/Sushi &&
sushi-rig down &&
scripts/build-string-machine-chorus.sh ~/Sushi/plugins &&
sushi-rig plugins add &&
sushi-rig plugins check &&
(cd tool && .venv/bin/python -m pytest tests/test_string_machine.py tests/test_synth_lead.py -rs) &&
sushi-rig up --rig string-machine
```

In order:

- `down`, for the reason it comes first for Rubber Band (above).
- The script builds in a temporary folder (seconds, with network to
  github.com) and replaces `plugins/string-machine-chorus.lv2`, putting the
  old one back if it fails. Nothing else in `plugins/` is touched.
- `plugins add` copies from `/usr/lib/lv2` and the multiarch folder
  `/usr/lib/x86_64-linux-gnu/lv2` (where Ubuntu may put `calf.lv2`, as on
  the owner's laptop, #188) only the bundles the manifest
  needs and `plugins/` lacks (here Calf's, abGate's and GxZita_rev1's, and GxEchoCat's if the pedals' steps have not put it there);
  a bundle already in `plugins/`, the amp and the built ones among them, is
  never touched. It is all or nothing: every bundle is copied into a staging
  folder inside `plugins/` that lilv cannot see, its links checked, and only
  then are they renamed into place. It refuses, copying nothing, if a bundle
  it would add has the name of one already there that provides something
  else, or if a link in one leads nowhere. Links are what make the copy
  matter: Ubuntu 24.04's `calf.lv2/calf.so` is a relative link out of its bundle
  (`../../x86_64-linux-gnu/calf/calf.so`), which a plain `cp -r` copies as a
  link to nothing; `add` and `assemble` point it at the file (#177). When
  a plugin the rig needs is in none of the folders `add` searched, it says
  where that plugin is instead; `up` says the same before it starts a rig
  that needs one `plugins/` lacks.
- `plugins check` fails if any URI the manifest lists does not resolve from
  `plugins/`, if any link in `plugins/` (but `archive/`) leads nowhere, or if
  a required plugin's binary is not a file, which is what a `cp -r` of Calf
  would leave.
- The tests check `plugins/` holds the pinned build and render each new
  plugin under this machine's Sushi; they need numpy, as the octave's do.
  The fast suite does not include them.
- `up --rig string-machine` starts it; `--rig synth-lead` starts the other.

## bluesbreaker, GlitchShifter and the Triple chorus: the alternatives

Three plugins the rig did not have, each an alternative to one already on it
(#325 to #327), each with a profile in `tool/examples/profiles/`:

- **bluesbreaker** (`urn:brummer:bluesbreaker`, 1 in, 1 out), brummer's
  Bluesbreaker-style overdrive, an alternative to GxTape. No distribution
  packages it. `scripts/build-bluesbreaker.sh` builds it from
  brummer10/bluesbreaker.lv2 at commit
  `3ec021c878a9cc9b9586db27cb7301bacf9de43f` (the repository has no tags),
  fetched by commit and checked. Only its DSP, one C++ file, is compiled; its
  makefile's X11 interface and the libxputty submodule it needs are not. The
  bundle takes the repository's MOD Turtle, which declares no interface.
  Licence 0BSD. Its own `Bypass` port is `lv2:enabled`: 1 is on, 0 bypasses
  it, so its profile keeps it hidden, at its default 1. The pedal goes on
  Volume (Level).
- **Airwindows GlitchShifter**
  (`https://hannesbraun.net/ns/lv2/airwindows/glitchshifter`, 2 in, 2 out), a
  pitch shifter with feedback, an alternative to SWH Reverse Delay. No
  distribution packages airwindows-lv2. `scripts/build-glitchshifter.sh`
  builds it from hannesbraun/airwindows-lv2's tag `v34.0`, which must be the
  commit `1dfdf2839166809701654bd44b2a3a018ec21bf1`. meson configures the
  project with upstream's options and builds GlitchShifter's library alone;
  the bundle, `airwindows-glitchshifter.lv2`, holds it, its Turtle and a
  manifest naming it alone, not upstream's `Airwindows.lv2` of over 300
  plugins. The two must not both be in `plugins/`: they declare the same URI.
  Licence MIT.
- **fomp's Triple chorus** (`http://drobilla.net/plugins/fomp/triple_chorus`,
  1 in, 3 out), Fons Adriaensen's three-line chorus, an alternative to Calf
  Multi Chorus, from the `fomp` package (Ubuntu 26.04: 1.2.4-1build1; CI's
  24.04: 1.2.2-2; the plugin's LV2 version is 2.0 in both). It is wet only.
  On a stereo track Sushi gives it its first two outputs, so the compiler
  puts no copy to stereo after it (`plugin-ports.txt` says `1 3`).

Each build script leaves its bundle in the folder it is given and nothing
anywhere else, needs no root, and keeps the bundle that folder had if it
fails, as the two above do. Each takes `--revert DIR`, which removes from
DIR the bundle it built and a staging folder (`.bluesbreaker-staging`,
`.airwindows-glitchshifter-staging`) a run that died left there, and nothing
else: a bundle of that name without the script's `BUILT-FROM` is refused, and
left; a staging folder holding `old.lv2`, the previous bundle a run that
failed could not put back, is left too, and said, for you to move back to
the bundle's name or remove. CI's image builds both, and installs `fomp`.

**On the rig machine**, once, and again whenever `plugins/` is rebuilt. The
second and third lines ask apt what it would do and stop if it would
upgrade or remove anything already installed, so the rig changes one thing at
a time. `--no-upgrade` keeps apt from upgrading the named packages the rig
already has (git, g++ and the like) just because a newer version is out; an
upgrade another package forces still stops it:

```bash
cd ~/Sushi &&
plan=$(LC_ALL=C apt-get install -s --no-upgrade --no-install-recommends fomp git g++ gcc libc6-dev meson ninja-build pkg-config lv2-dev) &&
if grep -E '^Inst [^ ]+ \[|^Remv ' <<<"$plan"; then echo "stop: apt would upgrade or remove the packages above"; false; fi &&
sudo apt-get install --no-upgrade --no-install-recommends fomp git g++ gcc libc6-dev meson ninja-build pkg-config lv2-dev &&
sushi-rig down &&
scripts/build-bluesbreaker.sh ~/Sushi/plugins &&
scripts/build-glitchshifter.sh ~/Sushi/plugins &&
sushi-rig plugins add &&
sushi-rig plugins check &&
(cd tool && .venv/bin/python -m pytest tests/test_bluesbreaker_glitchshifter_triple_chorus.py tests/test_tape_reverse_chorus.py -rs) &&
sushi-rig restart
```

If it prints `stop:`, nothing has been installed or changed. The lines above
it are the packages apt would upgrade (`Inst name [installed version]`) or
remove (`Remv`). Leave the rig as it is and send them on; do not run
`apt upgrade` to get past it, which would change the rig's packages all at
once. Run the steps again once they are settled, by an upgrade done on its
own and checked on its own.

Until it has run, `plugins check` fails, naming these three, and GxTape and
SWH Reverse Delay until `plugins add` has copied them; `plugins add` refuses,
naming these three: the manifest lists them. That refusal is for every
`plugins add`, not only these: from the day this is in the repository, a
`plugins add` for anything else refuses too until the steps above have run
(the two builds, and `fomp` installed, since `plugins add` copies the Triple
chorus from where apt puts it). To add other bundles first, waive the three
by name:

```bash
sushi-rig plugins add --waive http://drobilla.net/plugins/fomp/triple_chorus --waive urn:brummer:bluesbreaker --waive https://hannesbraun.net/ns/lv2/airwindows/glitchshifter
```

Each build takes seconds, with network to github.com. `plugins add` copies
`fomp.lv2` from where apt put it. To take them out again:

```bash
cd ~/Sushi &&
sushi-rig down &&
scripts/build-bluesbreaker.sh --revert ~/Sushi/plugins &&
scripts/build-glitchshifter.sh --revert ~/Sushi/plugins &&
rm -r ~/Sushi/plugins/fomp.lv2 &&
sudo apt remove fomp &&
sushi-rig restart
```

after which `plugins check` names the three as missing for as long as the
manifest lists them. The build packages stay installed.

Measured under Sushi 1.3.0 here (2026-12-08, offline, in CI's image, not on
the rig; `tool/tests/test_bluesbreaker_glitchshifter_triple_chorus.py`):
the Bluesbreaker's Level is low but not silent at 0 (-54.6 dBFS against the
guitar's -24.6), and most of its rise is in its first quarter (-18.8 at 25 %,
-7.0 at 100 %); its Gain moves the level under 1 dB; its own switch at 0
passes the guitar untouched. GlitchShifter's repeats, a fifth up, die away
even at Feedback 100 %. The Triple chorus is wet only and stereo.

## Choosing a plugin

Before a plugin goes into a rig, `probe` answers what you'd otherwise only
find out by trying it:

```bash
sushi-rig probe                 # everything on LV2_PATH, one line each
sushi-rig probe <uri>           # full detail for one plugin
sushi-rig probe <uri> --json    # same, machine-readable
sushi-rig probe amp/models/X.nam  # a NAM amp model: architecture, quality tiers,
                                  # and whether its sample rate matches the rig
```

It reads the plugin's own TTL through lilv, so every value is the plugin
author's declaration rather than our inference:

```
GxTubeScreamer  (Distortion Plugin)
  uri     http://guitarix.sourceforge.net/plugins/gxts9#ts9sim
  audio   1 in / 1 out
  config  drivable — all state lives in control ports
  4 parameter(s):
    Level                          [-20.0, 4.0]             default=-16.0
    Tone                           [100.0, 1000.0]          default=400.0
    Drive                          [0.0, 1.0]               default=0.5
    BYPASS                         [0.0, 1.0]               default=1.0  toggled
```

Two things there are invisible everywhere downstream. **Real-world ranges** —
Tone is 100–1000 Hz, which in a Sushi config appears only as a normalised
`0.0–1.0`. And **`config drivable`**, which is the question that actually
decides whether a plugin can be used at all.

A plugin is drivable only if all of its state lives in control ports. If it
keeps state elsewhere — a file, a model, an impulse response — it reaches it
through the LV2 `patch:`/`state:` extensions, which **Sushi does not support**.
Such a plugin loads without complaint and then silently ignores the part you
cared about. `probe` checks three signals for this (atom ports,
`patch:writable`, `state:interface`), because any one alone is insufficient:
`zeroconvolv` declares no atom ports and no `patch:writable` yet is entirely
driven by an IR file, and only `state:interface` reveals it. An atom port the
plugin declares `lv2:connectionOptional` does not count (#177), and nor does
an atom **output** (#58): the plugin writes to it (MIDI, notes to its own
GUI) and never reads state from it, and a plugin that takes state still
declares a `patch:writable` or `state:interface`. GxTuner, the guitar's tuner,
is the case: its one atom port is the MIDI out it writes while its `MIDI_ON`
is 1, which the compiler pins at 0 ([the rig file](rig-file.md#the-guitars-tuner-58)).
x42's tuner (tuna) is still not drivable, with an atom input, and Sushi
1.3.0 cannot host it anyway: it writes MIDI tuning SysEx, which Sushi copies
into 4 bytes and aborts on (`tool/spikes/tuner/README.md`).

Nor does a synth's MIDI input (#285): an atom **input** it needs connected
that declares `atom:supports midi:MidiEvent` and no other type. It is where
notes and performance messages arrive (bend, aftertouch, CCs, Program
Change), which Sushi sends from the track's MIDI connections, and it takes
no `patch:` or `state:` message. probe counts these as `midi_atom_inputs`
and says so:

```
MDA JX10  (Instrument Plugin)
  uri     http://drobilla.net/plugins/mda/JX10
  bundle  /usr/lib/lv2/mda.lv2
  audio   0 in / 2 out
  config  drivable — all state lives in control ports
          its atom input carries MIDI events and nothing else (atom:supports midi:MidiEvent): notes and performance messages from the track's MIDI connections, and no patch: or state: message
```

mda's JX10, DX10, EPiano and Piano are drivable for that reason. An input
that supports anything beside MIDI (`patch:Message`, `atom:Property`,
`time:Position`) still counts, as does one that declares nothing (x42's
tuner): x42's MIDI delay is not drivable, its input also taking the host's
transport. And a synth that keeps state still declares a `patch:writable` or
`state:interface`: Calf Monosynth, whose MIDI input is optional anyway, fails
on its `state:interface`.

Drivable does not mean MIDI cannot change a synth's sound. A Program Change
may load one of the synth's own presets, and a CC may move one of its
settings, inside the plugin, while its control ports, and so the page's
knobs, stay where they were. What reaches a synth is the compiler's to
choose, and a rig's synth channels (#286) are to send it notes and
performance messages, never a Program Change.

**GxTuner is in the manifest and not offered by the Library** (#58): every
rig with a guitar channel has it, the compiler's, on a track of its own, so
`GET /library` marks it `addable: false` with the reason, as it does the
neural amp. Its line in `plugin-ports.txt` is `1 1`: mono, on a track one
channel wide (two for a stereo guitar), with no copy to stereo, since the
track reaches no output.

Note that `probe` reads and reports — it doesn't write a catalogue or decide
which parameters are worth showing. Those are judgment calls, and keeping them
out of generated data is what makes the generated half safe to regenerate.

## `LV2_PATH`

**`LV2_PATH` must be set, or Sushi loads no LV2 plugins at all.** It exits 4
with `Failed to load tracks from the Json config file` — an error that never
mentions `LV2_PATH`. `lv2ls` is not a proxy for this: it finds plugins using
lilv's own defaults while Sushi finds none. `sushi-rig` sets it for everything
it starts; running `./sushi -c <config>` by hand hits this every time:

```bash
export LV2_PATH="$HOME/Sushi/plugins"
```

That single path is deliberate and complete, as above. Do not add
`/usr/lib/lv2`: it would let a config load against system plugins that
`plugins/` doesn't carry, which is exactly the silent portability break the
layout exists to prevent.

## Removed: gx_detune_, which can go silent an octave up

gx_detune_ is not a rig plugin any more (#423). The octave pair (gx_detune_, as
`octave_down` and `octave_up`) was taken out of every rig in `config/rigs/` on
2026-11-16 (#152), and electric-octave-up, which existed for its octave up,
was retired to `config/retired/`. Its replacement is `electric-octave`, on
Rubber Band 4.0 ([above](#rubber-band-40-built-for-the-octave)). #423 took
the plugin out of `plugin-manifest.txt` and `plugin-ports.txt`, so
`plugins/` is assembled without it, and the compiler refuses a rig that
loads it, saying why (`stereo.RETIRED_PLUGINS`). The frozen test rigs that
had the pair run Rubber Band's live shifter in its place. The retired v1
configs and their sources under `config/retired/` still name it, and are
history, not rigs. Its bundle is still on a machine with `guitarix-lv2`,
since that package ships every Guitarix plugin the rig uses.

What was found, for whoever puts it back: an octave up (gx_detune_ at +12)
has a plugin bug: on one or two loads in a hundred it starts putting out NaN
some seconds in, and keeps doing so until it is loaded again. What you hear
is the rig going silent, or a burst of noise, with nothing reported as wrong.
A fresh load (`sushi-rig restart`) clears it. Bypassing it is not expected to
help, since the NaN is held in the plugin's state and in any reverb after it;
that, like the bug on the rig at all, was never tried, only measured offline
(MANIFEST, 2026-11-03; `tool/spikes/gx_detune_nan/`). At no shift the bug
cannot reach the output.
