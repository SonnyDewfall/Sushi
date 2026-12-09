#!/usr/bin/env bash
# Build bluesbreaker.lv2, brummer's Bluesbreaker-style overdrive (#325):
# urn:brummer:bluesbreaker, 1 audio in, 1 out.
#
#   scripts/build-bluesbreaker.sh DIR            build, leaving DIR/bluesbreaker.lv2
#   scripts/build-bluesbreaker.sh --revert DIR   remove DIR/bluesbreaker.lv2, if this
#                                                script built it
#
# DIR is an LV2 directory: `sushi-rig plugins assemble --from DIR --from
# /usr/lib/lv2` takes the bundle from it, or DIR is plugins/ itself
# (docs/reference/plugins.md says which, on the rig and in CI's image).
# Nothing is installed anywhere else, and nothing here needs root.
#
# Why it is built: no distribution packages a Bluesbreaker-style LV2. Its
# repository's makefile also builds an X11 interface the rig cannot show, out
# of the libxputty submodule; the DSP is one C++ file that needs neither, so
# that file alone is compiled here, with the flags the research measured it
# with, and the bundle takes the repository's MOD Turtle, which declares the
# plugin and no interface, and its manifest naming the plugin alone.
#
# Licence: 0BSD (the repository's LICENSE).
#
# Pinned: the commit below, fetched by commit and checked, since the
# repository has no tags.
#
# --revert removes DIR/bluesbreaker.lv2 only when it carries this script's
# BUILT-FROM; anything else under that name is left alone, and said. It also
# removes a staging folder a run that died left, unless that holds old.lv2, a
# previous bundle a failed restore kept, which is said and left. While
# plugin-manifest.txt lists the plugin, `sushi-rig plugins check` then reports
# it missing.
#
# Needs network (github.com), and:
#   sudo apt install --no-upgrade git g++ lv2-dev
# The bundle links only the C++ runtime (libstdc++, libm, libgcc_s, libc).
set -euo pipefail

REPO=https://github.com/brummer10/bluesbreaker.lv2
COMMIT=3ec021c878a9cc9b9586db27cb7301bacf9de43f   # 2022-08-01, the repository's HEAD
URI=urn:brummer:bluesbreaker
NAME=bluesbreaker
me=build-bluesbreaker.sh
# The flags of the research's build, which its figures were measured with.
CXXFLAGS=(-fPIC -DPIC -O2 -Wall -funroll-loops -fomit-frame-pointer -fstack-protector -fvisibility=hidden)
LDFLAGS=(-shared -lm -Wl,-z,noexecstack -Wl,--no-undefined)

revert=0
if [ "${1:-}" = "--revert" ]; then revert=1; shift; fi
out=$(realpath -m "${1:?usage: $me [--revert] DIR (DIR/$NAME.lv2 is made, or removed)}")

ours() { [ -f "$1/BUILT-FROM" ] && grep -q "^bluesbreaker.lv2, commit " "$1/BUILT-FROM"; }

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
git -C "$src" fetch -q --depth 1 "$REPO" "$COMMIT"
git -C "$src" -c advice.detachedHead=false checkout -q FETCH_HEAD
got=$(git -C "$src" rev-parse HEAD)
if [ "$got" != "$COMMIT" ]; then
    echo "$me: fetched $got from $REPO, not the pinned $COMMIT; refusing to build it" >&2
    exit 1
fi

dir="$src/$NAME"
bundle="$work/$NAME.lv2"
mkdir -p "$bundle"
g++ "${CXXFLAGS[@]}" "$dir/$NAME.cpp" "${LDFLAGS[@]}" -o "$bundle/$NAME.so"
cp "$dir/MOD/$NAME.ttl" "$bundle/$NAME.ttl"
cp "$dir/manifest.ttl" "$bundle/manifest.ttl"

grep -q "<$URI>" "$bundle/manifest.ttl" || {
    echo "$me: the built bundle does not declare $URI" >&2; exit 1; }
if grep -q "guiext:binary\|guiext:ui\b\|ui:binary" "$bundle/$NAME.ttl"; then
    echo "$me: $NAME.ttl declares an interface, which this bundle has no binary for" >&2; exit 1
fi
# What it was built from, beside the Turtle; lilv reads only what manifest.ttl
# names, so this is for a person, for --revert, and for the tests.
printf 'bluesbreaker.lv2, commit %s, from %s\ng++ %s %s\n' \
    "$COMMIT" "$REPO" "${CXXFLAGS[*]}" "${LDFLAGS[*]}" > "$bundle/BUILT-FROM"

# Replace, not merge: the old bundle is renamed into the staging folder, then
# the new one into place; DIR is without the bundle only between two renames,
# and a run stopped there puts the old one back (restore_and_clean).
mkdir "$stage"
echo "# bluesbreaker staging: declares nothing (scripts/$me)." > "$stage/manifest.ttl"
cp -r "$bundle" "$stage/$NAME.lv2"
if [ -e "$out/$NAME.lv2" ]; then
    mv "$out/$NAME.lv2" "$stage/old.lv2"
fi
mv "$stage/$NAME.lv2" "$out/$NAME.lv2"
echo "built $out/$NAME.lv2 (bluesbreaker.lv2 $COMMIT)"
