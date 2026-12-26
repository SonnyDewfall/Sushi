# syntax=docker/dockerfile:1
#
# A "dummy rig": everything the full test suite and `sushi-rig verify --all` need,
# with no audio hardware, no JACK and no GUI -- so CI can run them without the
# rig machine. Build from the repository root:
#
#   docker build -f ci/Dockerfile -t sushi-rig-ci .
#
# What this reproduces from docs/reference/ (environment.md, plugins.md), and how:
#   plugins/   assembled from distro packages, Rubber Band 4.0.0 (built by
#              scripts/build-rubberband4.sh), string-machine chorus (built by
#              scripts/build-string-machine-chorus.sh), bluesbreaker (built by
#              scripts/build-bluesbreaker.sh) and Airwindows GlitchShifter
#              (built by scripts/build-glitchshifter.sh), each as on the rig, by
#              `sushi-rig plugins assemble`, then proven self-contained by
#              `sushi-rig plugins check` (which runs with LV2_PATH set to
#              plugins/ alone, as the rig does)
#   ./sushi    the Sushi AppImage, extracted
#   the amp    Carla and a jackd from Ubuntu, and the neural amp
#              (neural-amp-modeler-lv2) built by scripts/build-nam.sh into
#              /opt/nam, with NAM Core's small example model (#212). Only
#              tests/test_amp_e2e.py and tests/test_amp_channels_e2e.py use
#              them: the first plays a sine through Carla hosting NAM on a
#              dummy JACK server and measures that what comes out is amped;
#              the second runs a Carla for each channel's own amp (#128 part
#              3) on the same server. NAM is deliberately not in plugins/
#              (see there).
#   Sushi on JACK  the same jackd, and a stand-in for ALSA's sequencer built
#              into /opt/alsa-seq-standin (#400): Sushi's JACK frontend will
#              not start without /dev/snd/seq, which a container has not.
#              Only tests/test_live_add_sushi.py,
#              tests/test_live_channels_sushi.py and
#              tests/test_live_group_move_sushi.py use it, preloaded into
#              Sushi alone, to add channels to a running Sushi on JACK and
#              move them between recording groups.
#
# What it deliberately does NOT contain, and what that costs:
#   - PipeWire, `pw-jack` and qpwgraph. The rig runs Carla and Sushi under
#     PipeWire; here the amp's tests and the live Sushi tests run them under a
#     jackd and make the links themselves. Sushi and the amp are never run
#     together on JACK here: the amp's output in those tests goes to a
#     stand-in, or is rendered through Sushi's offline frontend after.
#   - ALSA's sequencer. Sushi on JACK gets the stand-in, which never delivers
#     a MIDI event, so nothing here plays MIDI into Sushi.
#
# VERIFIED: CI (.github/workflows/rig-container.yml) builds this image with the
# real Sushi 1.3.0, then runs the full suite and `sushi-rig verify --all` in
# it. It also builds locally with a stand-in in place of the Sushi AppImage.

# --- Rubber Band 4.0.0, built (#164) -----------------------------------------
#
# The octave pedal is Rubber Band 4.0's Live shifter
# (http://breakfastquay.com/rdf/lv2-rubberband#livemono), and Ubuntu 24.04
# packages only 3.3.0, which has none. It is built here by the same script, at
# the same pinned tag and commit, that builds it on the rig machine
# (scripts/build-rubberband4.sh; docs/reference/plugins.md), in a stage of its
# own so the compiler stays out of the image. Its bundle goes into plugins/
# below, through `plugins assemble`; the system's /usr/lib/lv2 keeps Ubuntu's
# 3.3.0 bundle, which lilv's default path and the tests that probe installed
# plugins read, and which plugins/ never holds.
FROM ubuntu:24.04 AS rubberband
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates git meson ninja-build g++ pkg-config \
        libfftw3-dev libsamplerate0-dev lv2-dev \
    && rm -rf /var/lib/apt/lists/*
COPY scripts/build-rubberband4.sh /build/build-rubberband4.sh
RUN /build/build-rubberband4.sh /opt/rubberband-4.0.0/lv2

# --- string-machine chorus, built (#177) ------------------------------------
#
# The string-machine rig's ensemble is string-machine chorus
# (http://jpcima.sdf1.org/lv2/string-machine-chorus), which no distribution
# packages. It is built here by the same script, at the same pinned commits,
# that builds it on the rig machine (scripts/build-string-machine-chorus.sh;
# docs/reference/plugins.md), in a stage of its own so the compiler stays out
# of the image. Its bundle goes into plugins/ below, through `plugins assemble`.
FROM ubuntu:24.04 AS string-machine-chorus
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates git gcc g++ libc6-dev \
    && rm -rf /var/lib/apt/lists/*
COPY scripts/build-string-machine-chorus.sh /build/build-string-machine-chorus.sh
RUN /build/build-string-machine-chorus.sh /opt/string-machine-chorus/lv2

# --- bluesbreaker and Airwindows GlitchShifter, built (#325, #326) ----------
#
# Two alternatives no distribution packages: brummer's Bluesbreaker-style
# overdrive (urn:brummer:bluesbreaker) and Airwindows GlitchShifter
# (https://hannesbraun.net/ns/lv2/airwindows/glitchshifter). Each is built
# here by the same script, at the same pinned commit, that builds it on the
# rig machine (scripts/build-bluesbreaker.sh, scripts/build-glitchshifter.sh;
# docs/reference/plugins.md), in a stage of its own so the compilers stay out
# of the image. Their bundles go into plugins/ below, through `plugins assemble`.
FROM ubuntu:24.04 AS bluesbreaker
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates git g++ libc6-dev lv2-dev \
    && rm -rf /var/lib/apt/lists/*
COPY scripts/build-bluesbreaker.sh /build/build-bluesbreaker.sh
RUN /build/build-bluesbreaker.sh /opt/bluesbreaker/lv2

FROM ubuntu:24.04 AS glitchshifter
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates git gcc libc6-dev meson ninja-build pkg-config lv2-dev \
    && rm -rf /var/lib/apt/lists/*
COPY scripts/build-glitchshifter.sh /build/build-glitchshifter.sh
RUN /build/build-glitchshifter.sh /opt/glitchshifter/lv2

# --- the neural amp, built (#212) -------------------------------------------
#
# neural-amp-modeler-lv2, which no distribution packages, at a pinned tag and
# commit (its submodules pinned by that commit), and NAM Core's example
# WaveNet model from the same tree, checked by sha256: scripts/build-nam.sh.
# In a stage of its own so the compiler stays out of the image. It goes to
# /opt/nam, not plugins/: see the plugins/ section below. About 2 minutes of
# compiling on four cores (114 s where it was written, 2026-12-24).
FROM ubuntu:24.04 AS nam
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates git cmake ninja-build g++ \
    && rm -rf /var/lib/apt/lists/*
COPY scripts/build-nam.sh /build/build-nam.sh
RUN /build/build-nam.sh /opt/nam

# --- a stand-in for ALSA's sequencer, built (#400) ---------------------------
#
# Sushi's JACK frontend opens ALSA's sequencer for MIDI and fails to start
# without /dev/snd/seq. tool/spikes/tuner/alsa_seq_standin.c answers those
# calls with a sequencer that never has an event; it is preloaded into Sushi
# alone by tests/test_live_add_sushi.py, tests/test_live_channels_sushi.py and
# tests/test_live_group_move_sushi.py, which look for it here by default. Built in
# a stage of its own so the
# compiler stays out of the image. A second or so.
FROM ubuntu:24.04 AS seq-standin
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev \
    && rm -rf /var/lib/apt/lists/*
COPY tool/spikes/tuner/alsa_seq_standin.c /build/alsa_seq_standin.c
RUN mkdir -p /opt/alsa-seq-standin \
    && gcc -shared -fPIC -O2 -Wall -Werror -o /opt/alsa-seq-standin/alsa_seq_standin.so \
        /build/alsa_seq_standin.c

FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

# --- system packages --------------------------------------------------------
#
# The first group is the plugin set: together these packages provide every URI
# in plugin-manifest.txt except the neural amp's, which is waived below, and
# the plugins built above: Rubber Band 4.0's Live shifter, string-machine
# chorus, bluesbreaker and GlitchShifter. libfftw3-double3 and libsamplerate0
# are what the Rubber Band build links at run time. swh-lv2 and ardour-lv2-plugins are there for
# `lcrDelay` and `urn:ardour:a-reverb`, which the configs load; calf-plugins
# and abgate for Calf's Envelope Filter and abGate (#177); fomp for its Triple
# chorus (#327). Checked with
# `sushi-rig plugins check` against a real Ubuntu 24.04 LV2 tree, not assumed.
#
# The second group is what the tool needs. `liblilv-dev` and `lv2-dev` are both
# required: python3-lilv's ctypes binding looks for the unversioned
# liblilv-0.so (docs/reference/environment.md).
#
RUN apt-get update && apt-get install -y --no-install-recommends \
        guitarix-lv2 mda-lv2 dpf-plugins-lv2 x42-plugins zynaddsubfx-lv2 \
        rubberband-lv2 swh-lv2 ardour-lv2-plugins calf-plugins abgate fomp \
        libfftw3-double3 libsamplerate0 \
        # Sushi is built with JACK and ALSA support and links those libraries
        # dynamically, and AppImages usually leave them out. With them, the
        # real Sushi starts here (CI); without them it would likely not.
        # libjack pinned to jackd2's version below (which depends on exactly
        # that version), so the server and the library the tests load agree.
        libjack-jackd2-0=1.9.21~dfsg-3ubuntu3 libasound2t64 \
        python3 python3-venv python3-pip python3-lilv \
        lilv-utils liblilv-dev lv2-dev \
        # git: a save reports the rig file's own git state (save.file_git_state)
        # and its tests build a real repository; the rig is always a checkout.
        git \
        # libatomic1: playwright's driver is a node binary carried in the wheel,
        # and playwright 1.65.1's (node 26) links libatomic.so.1, which a bare
        # ubuntu:24.04 does not have. `playwright install --with-deps` cannot
        # bring it: it is that node that runs the install, and it died loading
        # (2026-11-12, the first build to resolve 1.65.1; 1.64.1's node 24,
        # on the build before, does not link it). ci.yml's runner image has
        # the library, so the same playwright installed there without a word.
        libatomic1 \
        # The amp's host and a JACK server for it (#212, tests/test_amp_e2e.py).
        # Pinned, unlike the rest, so the amp's test runs the versions it was
        # written against: Ubuntu 24.04's own, from the release pocket, which
        # does not change. Carla's launcher runs on the image's Python 3.12
        # with Ubuntu's PyQt5 (the venv sees it, being --system-site-packages),
        # headless with `-n`. jackd only for the test's dummy server: the rig
        # runs Carla under PipeWire's `pw-jack`.
        carla=2.5.8-0ubuntu5 jackd2=1.9.21~dfsg-3ubuntu3 \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# --- Sushi ------------------------------------------------------------------
#
# The AppImage arrives through a named build context, `sushi`, holding one file,
# Sushi.AppImage. It is fetched BEFORE the build rather than in here, for two
# reasons:
#
#   - A failed fetch has to say why. Inside `docker build` a failing RUN reaches
#     CI as "exit code 1" and nothing else; on the runner, `gh release download`
#     can put the release's real asset list into a CI annotation.
#   - The image then needs no network credentials or build secrets.
#
# The workflow does the fetch (.github/workflows/rig-container.yml). Locally:
#   gh release download 1.3.0 --repo elk-audio/sushi \
#       --pattern 'sushi-linux-x86_64_1_3_0.zip' --dir ci/dl
#   unzip ci/dl/sushi-linux-x86_64_1_3_0.zip -d ci/dl/unzipped
#   mv "$(find ci/dl/unzipped -name '*.AppImage')" ci/dl/Sushi.AppImage
#   docker build -f ci/Dockerfile --build-context sushi=ci/dl -t sushi-rig-ci .
#
# Containers have no FUSE, so the AppImage cannot mount itself. Extracting it
# unpacks to ./squashfs-root, whose AppRun is the real entry point.
WORKDIR /opt/sushi
COPY --from=sushi --chmod=755 Sushi.AppImage /opt/sushi/Sushi.AppImage
RUN ./Sushi.AppImage --appimage-extract >/dev/null \
    && rm Sushi.AppImage \
    && test -x squashfs-root/AppRun

# --- the tool ---------------------------------------------------------------
#
# The repo lives at /rig. Editable install is required, not a convenience:
# `checkout_root()` finds the rig (config/, plugins/, ./sushi) relative to the
# package's own file, so a copy installed into site-packages would look for
# them in the wrong place.
#
# --system-site-packages is how the venv sees apt's python3-lilv, which has no
# PyPI wheel. `live` pins elkpy to the rig's 1.3.0, which installs cleanly on
# Ubuntu's Python 3.12 (checked in this image; ci.yml's 3.14 leg installs it
# too). 1.3.0 compiles Sushi's proto when a controller is constructed, into
# the working directory or beside the script that is running, and imports it
# from sys.path, so the
# suite is run as `python -m pytest` (CMD below). `audio` brings numpy, without which the
# signal and analysis tests skip -- and a skip fails the job. `agent` brings
# aiohttp, for the same reason, and `capture` brings JACK-Client, which needs the
# libjack the apt line above installs: without both the capture tests skip.
# `midi` brings alsa-midi, which links the libasound2t64 installed above; without
# it test_midi_alsa.py skips. `ui-test` brings playwright, for the web UI's
# browser tests (#31), which skip without it.
COPY . /rig
WORKDIR /rig
RUN python3 -m venv --system-site-packages /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir -e "/rig/tool[dev,live,audio,agent,capture,midi,ui-test]"
ENV PATH="/opt/venv/bin:${PATH}"

# --- Chromium, for the web UI's browser tests --------------------------------
#
# The playwright package carries no browser. `playwright install` downloads the
# Chromium build matching the installed playwright from Playwright's own CDN
# (network at build time, as pip and apt already need), and --with-deps runs
# apt-get for the system libraries it links (this image is root, so no sudo).
# Fixed path, so the browser does not depend on whose HOME the tests run under.
# Without this the browser tests would fail to launch Chromium -- a failure,
# not a skip, by design (tests/test_ui.py). NOT VERIFIED: this step was written
# where Docker could not be run; the first CI build of it is its test.
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright
RUN playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/*

# `./sushi` at the repo root is where tests/test_configs.py and docs/reference/ look.
RUN ln -s /opt/sushi/squashfs-root/AppRun /rig/sushi

# --- plugins/ ---------------------------------------------------------------
#
# Every URI the rig needs comes from the packages above *except the neural amp*,
# which no distro packages and which therefore has to be waived by name.
#
# The waiver is the point, not a workaround. NAM is the one component
# `plugins assemble` cannot reproduce, so it is the one most likely to be
# missing on a fresh machine — and until the URI was added to
# `plugin-manifest.txt`, `check` did not know to look for it and would report
# every URI resolving while `plugins/` held no amp at all. Naming it here makes
# "NAM is the thing you carry by hand" something the build says out loud on
# every run, which is the same bargain `--waive` was built for.
#
# The image does have an amp now (#212), in /opt/nam, and it stays out of
# plugins/ and waived here: plugins/ is what every Sushi-side test and
# `plugins check` read as the rig's tree, and the amp's test points Carla's
# LV2_PATH at /opt/nam/lv2 instead. Whether CI's plugins/ should carry NAM as
# the rig's does is a separate change, not made.
#
# Rubber Band's directory comes first, and both trees hold a rubberband.lv2
# declaring the same URIs. lilv takes the higher lv2:minorVersion for each URI
# (4.0.0's 6 against 3.3.0's 4) and ignores the older bundle, so every Rubber
# Band URI resolves to 4.0.0's; were it ever split between the two, `assemble`
# would refuse the two bundles of one name, and `check` fails a plugins/ whose
# Rubber Band has no Live shifter. tests/test_octave.py checks plugins/ holds
# the pinned build and renders it under Sushi.
#
# string-machine chorus comes from its stage too, and no package declares its
# URI, so `assemble` takes it from there and `check` fails a plugins/ without
# it. tests/test_string_machine.py checks plugins/ holds the pinned build and
# renders it under Sushi. calf.lv2's binary is a relative link out of its bundle in
# Ubuntu's package, which `assemble` points at the file (plugins.copy_bundles);
# `check` fails a plugins/ with a link that leads nowhere or a required
# plugin's binary missing.
ARG NAM_URI=http://github.com/mikeoliphant/neural-amp-modeler-lv2
COPY --from=rubberband /opt/rubberband-4.0.0/lv2 /opt/rubberband-4.0.0/lv2
COPY --from=string-machine-chorus /opt/string-machine-chorus/lv2 /opt/string-machine-chorus/lv2
COPY --from=bluesbreaker /opt/bluesbreaker/lv2 /opt/bluesbreaker/lv2
COPY --from=glitchshifter /opt/glitchshifter/lv2 /opt/glitchshifter/lv2
COPY --from=nam /opt/nam /opt/nam
COPY --from=seq-standin /opt/alsa-seq-standin /opt/alsa-seq-standin
RUN sushi-rig plugins assemble --from /opt/rubberband-4.0.0/lv2 \
        --from /opt/string-machine-chorus/lv2 --from /opt/bluesbreaker/lv2 \
        --from /opt/glitchshifter/lv2 --from /usr/lib/lv2 \
        --to /rig/plugins --waive "$NAM_URI" \
    && sushi-rig plugins check /rig/plugins --waive "$NAM_URI" \
    && grep -q 'Rubber Band v4.0.0' /rig/plugins/rubberband.lv2/BUILT-FROM \
    && ! ldd /rig/plugins/rubberband.lv2/lv2-rubberband.so | grep 'not found' \
    && grep -q 'string-machine commit 7050cb1516fbaf5aaaa2c6cc9999fe5ac100d746' \
        /rig/plugins/string-machine-chorus.lv2/BUILT-FROM \
    && ! ldd /rig/plugins/string-machine-chorus.lv2/string-machine-chorus.so | grep 'not found' \
    && grep -q 'commit 3ec021c878a9cc9b9586db27cb7301bacf9de43f' /rig/plugins/bluesbreaker.lv2/BUILT-FROM \
    && ! ldd /rig/plugins/bluesbreaker.lv2/bluesbreaker.so | grep 'not found' \
    && grep -q 'airwindows-lv2 v34.0, commit 1dfdf2839166809701654bd44b2a3a018ec21bf1' \
        /rig/plugins/airwindows-glitchshifter.lv2/BUILT-FROM \
    && ! ldd /rig/plugins/airwindows-glitchshifter.lv2/GlitchShifter.so | grep 'not found'

# --- the rig machine's layout, for tests/test_probe.py ----------------------
#
# Those tests look for the rig where the rig machine keeps it, not relative to
# the checkout: plugins at ~/Sushi/plugins (machine-wide and untracked, so that
# a git worktree can share it) and the CLI at tool/.venv/bin/sushi-rig. Without
# these two links the five tests marked needs_rig_plugins skip with "folder not
# present" -- found by running the whole suite here, where it had never run --
# and a skip fails the job. Linking is cheaper than teaching the tests about
# the container, and keeps them asserting against the layout the rig really has.
RUN ln -s /rig /root/Sushi \
    && ln -s /opt/venv /rig/tool/.venv

# --- preflight --------------------------------------------------------------
#
# docs/reference/environment.md: Sushi is built with lv2, so `./sushi --version`
# must list it. `test -x` follows the symlink, so a
# dangling link fails the build here instead of letting tests/test_configs.py
# skip itself silently (its `needs_sushi` marker skips when ./sushi is absent).
RUN test -x /rig/sushi \
    && /rig/sushi --version | tee /dev/stderr | grep -qi lv2

# The amp's (#212): the pinned build, linked, seen by lilv on its own path,
# with its model; and the host and server on PATH. A missing one would make
# tests/test_amp_e2e.py and tests/test_amp_channels_e2e.py skip, which fails
# the job; this says which, earlier.
RUN grep -q 'neural-amp-modeler-lv2 v0.2.5, commit e9a4e4ad12f3464fe6f3bf8583ea2a03854cb460' \
        /opt/nam/BUILT-FROM \
    && ! ldd /opt/nam/lv2/neural_amp_modeler.lv2/neural_amp_modeler.so | grep 'not found' \
    && LV2_PATH=/opt/nam/lv2 lv2ls | grep -qx "$NAM_URI" \
    && test -f /opt/nam/model/test.nam \
    && command -v carla && command -v jackd

# The live-add, live-channel and group-move tests' (#400): the sequencer
# stand-in, with the calls Sushi makes. Without it tests/test_live_add_sushi.py,
# tests/test_live_channels_sushi.py and tests/test_live_group_move_sushi.py
# skip, which fails the job.
RUN python3 -c "import ctypes; ctypes.CDLL('/opt/alsa-seq-standin/alsa_seq_standin.so').snd_seq_open"

WORKDIR /rig/tool
CMD ["python", "-m", "pytest", "-rs"]
