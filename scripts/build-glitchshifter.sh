#!/usr/bin/env bash
# Build Airwindows GlitchShifter's LV2 bundle (airwindows-glitchshifter.lv2),
# a pitch shifter with feedback (#326):
# https://hannesbraun.net/ns/lv2/airwindows/glitchshifter, 2 audio in, 2 out.
#
#   scripts/build-glitchshifter.sh DIR            build, leaving
#                                                 DIR/airwindows-glitchshifter.lv2
#   scripts/build-glitchshifter.sh --revert DIR   remove it, if this script built it
#
# DIR is an LV2 directory: `sushi-rig plugins assemble --from DIR --from
# /usr/lib/lv2` takes the bundle from it, or DIR is plugins/ itself
# (docs/reference/plugins.md says which, on the rig and in CI's image).
# Nothing is installed anywhere else, and nothing here needs root.
#
# Why it is built: no distribution packages airwindows-lv2. Its meson build
# makes one bundle, Airwindows.lv2, of every Airwindows plugin (over 300);
# here meson configures it with upstream's defaults and builds the one
# plugin's library, and the bundle holds that library, its Turtle and a
# manifest naming it alone, so lilv reads one plugin's files, not 300.
# Its own name keeps it apart from a whole Airwindows.lv2; the two must not
# both be in plugins/, where they would declare the same URI.
#
# Licence: MIT (the repository's LICENSE).
#
# Pinned: the tag v34.0 and the commit it names, checked after the fetch, so a
# moved tag fails here instead of building something else.
#
# --revert removes DIR/airwindows-glitchshifter.lv2 only when it carries this
# script's BUILT-FROM; anything else under that name is left alone, and said.
# It also removes a staging folder a run that died left, unless that holds
# old.lv2, a previous bundle a failed restore kept, which is said and left.
# While plugin-manifest.txt lists the plugin, `sushi-rig plugins check` then
# reports it missing.
#
# Needs network (github.com), and:
#   sudo apt install --no-upgrade git gcc libc6-dev meson ninja-build pkg-config lv2-dev
# The bundle links only libm and libc.
set -euo pipefail

REPO=https://github.com/hannesbraun/airwindows-lv2
TAG=v34.0
COMMIT=1dfdf2839166809701654bd44b2a3a018ec21bf1   # 2025-11-02
URI=https://hannesbraun.net/ns/lv2/airwindows/glitchshifter
PLUGIN=GlitchShifter
NAME=airwindows-glitchshifter
me=build-glitchshifter.sh

revert=0
if [ "${1:-}" = "--revert" ]; then revert=1; shift; fi
out=$(realpath -m "${1:?usage: $me [--revert] DIR (DIR/$NAME.lv2 is made, or removed)}")

ours() { [ -f "$1/BUILT-FROM" ] && grep -q "^airwindows-lv2 $TAG, commit " "$1/BUILT-FROM"; }

if [ "$revert" -eq 1 ]; then
    if [ ! -e "$out/$NAME.lv2" ]; then
        echo "$me: $out/$NAME.lv2 is not there: nothing to remove"
    elif ours "$out/$NAME.lv2"; then
        rm -rf "$out/$NAME.lv2"
        echo "removed $out/$NAME.lv2"
    else
        echo "$me: $out/$NAME.lv2 has no BUILT-FROM of this script's: not made by it, left alone" >&2
        exit 1
    fi
    # A staging folder left by a run that died: removed, unless it holds the
    # bundle a failed restore kept there (old.lv2), which is said instead.
    if [ -d "$out/.$NAME-staging/old.lv2" ]; then
        echo "$me: kept $out/.$NAME-staging: it holds old.lv2, a previous bundle a failed run" \
             "could not put back; move it to $out/$NAME.lv2 or remove it by hand" >&2
    else
        rm -rf "$out/.$NAME-staging"
    fi
    exit 0
fi

mkdir -p "$out"
# Staged inside DIR, one level down in a folder whose manifest declares
# nothing, so the swap below is two renames on one filesystem and a folder
# left by a run that died is never loaded as a second bundle (as
# build-rubberband4.sh does). Cleaning up, at the start for a leftover and on
# any exit of this run, never loses the bundle DIR had: if the old one was
# moved aside and the new one is not in its place, it is moved back first,
# and if that fails the staging folder is kept, with it inside.
stage="$out/.$NAME-staging"
work=""
restore_and_clean() {
    [ -n "$work" ] && rm -rf "$work"
    if [ -d "$stage/old.lv2" ] && [ ! -e "$out/$NAME.lv2" ]; then
        if ! mv "$stage/old.lv2" "$out/$NAME.lv2"; then
            echo "$me: could not put the previous bundle back; it is" \
                 "$stage/old.lv2: move it to $out/$NAME.lv2 by hand" >&2
            return
        fi
        echo "$me: put the previous $out/$NAME.lv2 back" >&2
    fi
    rm -rf "$stage"
}
restore_and_clean
work=$(mktemp -d)
trap restore_and_clean EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

src="$work/src"
git init -q "$src"
git -C "$src" fetch -q --depth 1 "$REPO" "refs/tags/$TAG:refs/tags/$TAG"
got=$(git -C "$src" rev-parse "$TAG^{commit}")
if [ "$got" != "$COMMIT" ]; then
    echo "$me: $REPO's $TAG is $got, not the pinned $COMMIT; refusing to build it" >&2
    exit 1
fi
git -C "$src" -c advice.detachedHead=false checkout -q "$COMMIT"

# Upstream's own options (meson.build's default_options: release, -O3, c99).
meson setup "$work/build" "$src" >"$work/setup.log" || { cat "$work/setup.log" >&2; exit 1; }
ninja -C "$work/build" "$PLUGIN.so" >"$work/build.log" || { tail -40 "$work/build.log" >&2; exit 1; }

bundle="$work/$NAME.lv2"
mkdir -p "$bundle"
cp "$work/build/$PLUGIN.so" "$src/src/$PLUGIN/$PLUGIN.ttl" "$bundle/"
# The plugin's entry from upstream's manifest, alone.
cat > "$bundle/manifest.ttl" <<EOF
@prefix lv2:  <http://lv2plug.in/ns/lv2core#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .

<$URI>
	a lv2:Plugin ;
	lv2:binary <$PLUGIN.so> ;
	rdfs:seeAlso <$PLUGIN.ttl> .
EOF
grep -q "^<$URI>" "$work/build/manifest.ttl" || {
    echo "$me: upstream's manifest does not declare $URI" >&2; exit 1; }
grep -q "<$URI>" "$bundle/$PLUGIN.ttl" || {
    echo "$me: $PLUGIN.ttl does not describe $URI" >&2; exit 1; }
# What it was built from, beside the Turtle; lilv reads only what manifest.ttl
# names, so this is for a person, for --revert, and for the tests.
printf 'airwindows-lv2 %s, commit %s, from %s\nmeson defaults, target %s.so\n' \
    "$TAG" "$COMMIT" "$REPO" "$PLUGIN" > "$bundle/BUILT-FROM"

# Replace, not merge: the old bundle is renamed into the staging folder, then
# the new one into place; DIR is without the bundle only between two renames,
# and a run stopped there puts the old one back (restore_and_clean).
mkdir "$stage"
echo "# GlitchShifter staging: declares nothing (scripts/$me)." > "$stage/manifest.ttl"
cp -r "$bundle" "$stage/$NAME.lv2"
if [ -e "$out/$NAME.lv2" ]; then
    mv "$out/$NAME.lv2" "$stage/old.lv2"
fi
mv "$stage/$NAME.lv2" "$out/$NAME.lv2"
echo "built $out/$NAME.lv2 (airwindows-lv2 $TAG, $COMMIT)"
