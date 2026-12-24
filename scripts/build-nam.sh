#!/usr/bin/env bash
# Build the neural amp, neural-amp-modeler-lv2, for CI's image (#212), and
# put a small, freely licensed model beside it for the amp's end-to-end test.
#
#   scripts/build-nam.sh DIR
#
# makes
#   DIR/lv2/neural_amp_modeler.lv2/   the plugin, http://github.com/mikeoliphant/neural-amp-modeler-lv2
#   DIR/model/test.nam                NAM Core's example WaveNet model, 48 kHz
#   DIR/model/LICENSE                 that model's licence (MIT)
#   DIR/BUILT-FROM                    what both were made from
#
# It refuses a DIR that already has a bundle or a model in it: it never
# replaces anything. Nothing is installed anywhere else, and nothing here
# needs root.
#
# What it is for: ci/Dockerfile builds it in a stage of its own, and
# tests/test_amp_e2e.py plays a sine through Carla hosting it, as the rig
# hosts the amp. It is NOT how the rig gets its amp, which is built or
# installed by hand there (docs/reference/dependencies.md), and it has not
# been run on the rig machine.
#
# Why built: no distribution packages it. The upstream releases carry Linux
# builds too; building from the tag keeps the image to one kind of source,
# a pinned commit, as the other built plugins are.
#
# Pinned: the tag's commit, fetched by commit and checked. Its submodules
# (NeuralAudio, which carries NAM Core, RTNeural and Eigen, and LV2's
# headers) are the commits that commit records, so the one hash pins the
# whole tree; their commits are written to BUILT-FROM. The model is a file
# inside NAM Core at that pinned commit and is checked by sha256 as well, so
# a different file under the same name fails here rather than in a test.
#
# Licences: the plugin is GPL-3.0 (its LICENCE.md); it is built into CI's
# image and not distributed. The model and NAM Core are MIT (NAM Core's
# LICENSE, copied beside the model).
#
# Needs network (github.com), and:
#   sudo apt install --no-upgrade ca-certificates git cmake ninja-build g++
# The plugin links only the C++ runtime (libstdc++, libm, libgcc_s, libc).
set -euo pipefail

REPO=https://github.com/mikeoliphant/neural-amp-modeler-lv2
TAG=v0.2.5
COMMIT=e9a4e4ad12f3464fe6f3bf8583ea2a03854cb460   # v0.2.5, 2026-12-20
URI=http://github.com/mikeoliphant/neural-amp-modeler-lv2
# NAM Core's example model, a WaveNet "Test Model" by NAM's author, trained at
# 48 kHz, the rig's rate (amp.RIG_SAMPLE_RATE), 3941 bytes.
MODEL=deps/NeuralAudio/deps/NeuralAmpModelerCore/example_models/wavenet.nam
MODEL_SHA256=66bda2b379289eff079c0755588bc9a92760654d9cc9af1b97cf30d0e92b167d
MODEL_LICENSE=deps/NeuralAudio/deps/NeuralAmpModelerCore/LICENSE
me=build-nam.sh

out=$(realpath -m "${1:?usage: $me DIR (DIR/lv2/neural_amp_modeler.lv2 and DIR/model/ are made)}")
for made in "$out/lv2/neural_amp_modeler.lv2" "$out/model/test.nam"; do
    if [ -e "$made" ]; then
        echo "$me: $made is already there; this script never replaces one: remove it first" >&2
        exit 1
    fi
done

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

src="$work/src"
git init -q "$src"
git -C "$src" fetch -q --depth 1 "$REPO" "$COMMIT"
git -C "$src" -c advice.detachedHead=false checkout -q FETCH_HEAD
got=$(git -C "$src" rev-parse HEAD)
if [ "$got" != "$COMMIT" ]; then
    echo "$me: fetched $got from $REPO, not the pinned $COMMIT; refusing to build it" >&2
    exit 1
fi
git -C "$src" submodule -q update --init --recursive --depth 1

got=$(sha256sum "$src/$MODEL" | cut -d' ' -f1)
if [ "$got" != "$MODEL_SHA256" ]; then
    echo "$me: $MODEL has sha256 $got, not the pinned $MODEL_SHA256; refusing it" >&2
    exit 1
fi

# Release, and no -DUSE_NATIVE_ARCH: the image is built on one runner and its
# tests may run on another CPU.
cmake -S "$src" -B "$work/build" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$work/cmake.log" \
    || { tail -n 40 "$work/cmake.log" >&2; exit 1; }
cmake --build "$work/build" > "$work/build.log" \
    || { tail -n 40 "$work/build.log" >&2; exit 1; }

bundle="$work/build/neural_amp_modeler.lv2"
grep -q "<$URI>" "$bundle/manifest.ttl" || {
    echo "$me: the built bundle does not declare $URI" >&2; exit 1; }
test -f "$bundle/neural_amp_modeler.so"
if ldd "$bundle/neural_amp_modeler.so" | grep -q 'not found'; then
    ldd "$bundle/neural_amp_modeler.so" >&2
    echo "$me: the plugin links a library this machine does not have" >&2
    exit 1
fi

mkdir -p "$out/lv2" "$out/model"
cp -r "$bundle" "$out/lv2/neural_amp_modeler.lv2"
cp "$src/$MODEL" "$out/model/test.nam"
cp "$src/$MODEL_LICENSE" "$out/model/LICENSE"
{
    printf 'neural-amp-modeler-lv2 %s, commit %s, from %s\n' "$TAG" "$COMMIT" "$REPO"
    printf 'cmake -G Ninja -DCMAKE_BUILD_TYPE=Release\n'
    printf 'submodules:\n'
    git -C "$src" submodule status --recursive | sed 's/^[ +-]*/  /; s/ ([^)]*)$//'
    printf 'model: %s, sha256 %s (MIT)\n' "$MODEL" "$MODEL_SHA256"
} > "$out/BUILT-FROM"
echo "built $out/lv2/neural_amp_modeler.lv2 (neural-amp-modeler-lv2 $TAG $COMMIT) and $out/model/test.nam"
