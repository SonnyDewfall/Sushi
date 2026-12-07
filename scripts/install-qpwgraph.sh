#!/usr/bin/env bash
# Build qpwgraph 1.0.5 from source and make it the one the rig starts, or put
# the rig back on the distribution's (#321).
#
#   scripts/install-qpwgraph.sh            build, install, switch to 1.0.5
#   scripts/install-qpwgraph.sh --revert   back to apt's qpwgraph (0.9.9-1)
#   scripts/install-qpwgraph.sh --yes ...  the same, apt asking nothing
#
# Run as yourself, not as root: it builds in a temporary folder as you and
# uses sudo for the four things that need it (apt, the prefix, the link, and
# removing them again).
#
# Why: 1.0.5 recovers from the single-instance key a killed qpwgraph leaves
# behind (upstream commit 46dc7a1, issue #39), which is the first cause of #14.
# Ubuntu 26.04 packages 0.9.9-1, so 1.0.5 is built here.
#
# Where it goes, and which one the rig runs. The rig starts `qpwgraph` by name
# (sushi_rig/rig.py), so PATH decides. 1.0.5 is installed whole under
# /opt/qpwgraph-1.0.5, and /usr/local/bin/qpwgraph is a link to its binary:
# /usr/local/bin comes before /usr/bin in Ubuntu's PATH and in the systemd
# user manager's, which is the agent's. apt's 0.9.9 stays at /usr/bin/qpwgraph,
# untouched, and --revert removes the link and /opt/qpwgraph-1.0.5, nothing
# else, so PATH finds apt's again. Both are checked at the end of each run.
#
# Pinned: the tag v1.0.5 and the commit it names, checked after the fetch, so a
# moved tag fails here instead of building something else. Built from a plain
# export of that commit (git archive), as Debian builds from a tarball: with a
# .git present, upstream's CMakeLists asks `git describe` for the version and
# would call it "1.0.5 [HEAD]", which qpwgraph then writes into every patchbay
# it saves.
#
# The cmake options are upstream's defaults, spelled out (Debian's build of
# 0.9.9 sets only CONFIG_ALSA_MIDI=ON): Qt 6, ALSA MIDI, the tray icon, and
# the single instance, which is what 46dc7a1 fixes.
#
# Needs network (github.com). Nothing here touches PipeWire, WirePlumber,
# their configuration, the machine files or the patchbays, and a qpwgraph
# that is running is left running: the rig's next start stops it and starts
# the one PATH finds.
set -euo pipefail

TAG=v1.0.5
COMMIT=60aba1ea8bc95cc67ff52db593131936da746e6a
VERSION=1.0.5
REPO=https://github.com/rncbc/qpwgraph
PREFIX=/opt/qpwgraph-$VERSION
LINK=/usr/local/bin/qpwgraph
APT_QPWGRAPH=/usr/bin/qpwgraph
# What upstream's CMakeLists needs on Ubuntu 26.04 (Qt 6.10, PipeWire 1.6);
# enough in a clean ubuntu:26.04 container. The built binary links the same
# Qt, PipeWire and ALSA libraries as apt's 0.9.9, and loads the same display
# plugins (libqt6gui6's), so only qpwgraph's own code differs.
BUILD_DEPS=(git ca-certificates g++ make cmake pkgconf qt6-base-dev qt6-svg-dev
            libasound2-dev libpipewire-0.3-dev)
CMAKE_OPTIONS=(-DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PREFIX"
               -DCONFIG_QT6=ON -DCONFIG_ALSA_MIDI=ON -DCONFIG_SYSTEM_TRAY=ON
               -DCONFIG_XUNIQUE=ON)

me=install-qpwgraph.sh
# What is built is copied into /opt with its modes, so they are set here and
# again on the copy: a group- or world-writable file on root's PATH is a way in.
umask 022
die() { echo "$me: $*" >&2; exit 1; }

revert=0 yes=()
for arg in "$@"; do
    case $arg in
        --revert) revert=1 ;;
        --yes) yes=(-y) ;;
        -h|--help) sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) die "unknown argument $arg (try --help)" ;;
    esac
done
[ "$(id -u)" -ne 0 ] || die "run this as yourself, not as root: it builds as you and uses sudo where it must"

# The version a qpwgraph binary reports. `--version` prints to stderr and
# exits 1, and it needs no display with the offscreen platform.
version_of() {
    local out
    out=$(QT_QPA_PLATFORM=offscreen "$1" --version 2>&1 || true)
    sed -n 's/^qpwgraph \([0-9][^ ]*\).*/\1/p' <<<"$out" | head -n 1
}

# Which qpwgraph a fresh lookup finds, as the rig's next start will, and what
# it says it is. Then the agent's PATH, when there is a user manager to ask.
report() {
    local found
    hash -r
    found=$(command -v qpwgraph || true)
    [ -n "$found" ] || die "no qpwgraph on PATH ($PATH)"
    echo "qpwgraph on PATH: $found -> $(readlink -f "$found"), version $(version_of "$found")"
    local manager_path
    if manager_path=$(systemctl --user show-environment 2>/dev/null | sed -n 's/^PATH=//p') \
            && [ -n "$manager_path" ]; then
        found=$(PATH=$manager_path command -v qpwgraph || true)
        echo "the agent's (systemd user manager's) PATH finds: ${found:-nothing}"
    else
        echo "no systemd user manager to ask for the agent's PATH; check it with:" \
             "systemctl --user show-environment | grep ^PATH"
    fi
    local pid
    for pid in $(pgrep -x qpwgraph || true); do
        echo "a qpwgraph is running (pid $pid, $(readlink "/proc/$pid/exe" 2>/dev/null || echo '?'));" \
             "the rig's next start replaces it"
    done
}

if [ "$revert" -eq 1 ]; then
    [ -x "$APT_QPWGRAPH" ] || die "$APT_QPWGRAPH is not there, so there is nothing to go back to:" \
        "sudo apt install qpwgraph, then run this again"
    if [ -L "$LINK" ]; then
        [ "$(readlink "$LINK")" = "$PREFIX/bin/qpwgraph" ] \
            || die "$LINK points at $(readlink "$LINK"), not this script's $PREFIX: left alone"
        echo "removing $LINK"
        sudo rm -f "$LINK"
    elif [ -e "$LINK" ]; then
        die "$LINK is not a link this script made: left alone"
    fi
    if [ -d "$PREFIX" ]; then
        echo "removing $PREFIX"
        sudo rm -rf "$PREFIX"
    fi
    report
    got=$(version_of "$(command -v qpwgraph)")
    [ "$(command -v qpwgraph)" = "$APT_QPWGRAPH" ] \
        || die "PATH still finds $(command -v qpwgraph), not $APT_QPWGRAPH"
    echo "reverted: the rig starts apt's qpwgraph $got. The build packages are" \
         "still installed: ${BUILD_DEPS[*]}"
    exit 0
fi

# Refuse before building anything if the link's place is taken by something
# this script did not make.
if [ -e "$LINK" ] || [ -L "$LINK" ]; then
    [ -L "$LINK" ] && [ "$(readlink "$LINK")" = "$PREFIX/bin/qpwgraph" ] \
        || die "$LINK exists and is not this script's link to $PREFIX: move it, then run this again"
fi

missing=()
for pkg in "${BUILD_DEPS[@]}"; do
    dpkg-query -W -f='${Status}' "$pkg" 2>/dev/null | grep -q '^install ok installed$' \
        || missing+=("$pkg")
done
if [ "${#missing[@]}" -gt 0 ]; then
    echo "apt will install (to build qpwgraph $VERSION): ${missing[*]}"
    echo "  sudo apt-get install --no-install-recommends ${yes[*]} ${missing[*]}"
    sudo apt-get install --no-install-recommends "${yes[@]}" "${missing[@]}"
else
    echo "the build packages are all installed already: ${BUILD_DEPS[*]}"
fi

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

git init -q "$work/git"
git -C "$work/git" fetch -q --depth 1 "$REPO" "refs/tags/$TAG:refs/tags/$TAG"
got=$(git -C "$work/git" rev-parse "$TAG^{commit}")
if [ "$got" != "$COMMIT" ]; then
    die "$REPO's $TAG is $got, not the pinned $COMMIT; refusing to build it"
fi
mkdir "$work/src"
git -C "$work/git" archive "$COMMIT" | tar -x -C "$work/src"

# GIT_DIR pointing nowhere: cmake's `git describe` must not find a repository
# above the temporary folder either, or that repository names the version.
GIT_DIR="$work/no-git" cmake -S "$work/src" -B "$work/build" "${CMAKE_OPTIONS[@]}" \
    >"$work/configure.log" 2>&1 || { cat "$work/configure.log" >&2; exit 1; }
grep -q "qpwgraph $VERSION (Qt 6\." "$work/configure.log" \
    || { cat "$work/configure.log" >&2; die "cmake did not configure qpwgraph $VERSION against Qt 6"; }
echo "building qpwgraph $VERSION ($COMMIT)"
cmake --build "$work/build" -j"$(nproc)" >"$work/build.log" 2>&1 \
    || { tail -n 40 "$work/build.log" >&2; exit 1; }
DESTDIR="$work/stage" cmake --install "$work/build" >"$work/install.log" 2>&1 \
    || { cat "$work/install.log" >&2; exit 1; }

staged="$work/stage$PREFIX"
[ "$(version_of "$staged/bin/qpwgraph")" = "$VERSION" ] \
    || die "the built binary does not say it is $VERSION: $(version_of "$staged/bin/qpwgraph")"
printf 'qpwgraph %s, commit %s, from %s\ncmake %s\n' \
    "$TAG" "$COMMIT" "$REPO" "${CMAKE_OPTIONS[*]}" > "$staged/BUILT-FROM"

echo "installing $PREFIX and linking $LINK to it"
sudo rm -rf "$PREFIX.new"
sudo cp -a "$staged" "$PREFIX.new"
sudo chown -R root:root "$PREFIX.new"
sudo chmod -R u=rwX,go=rX "$PREFIX.new"
sudo rm -rf "$PREFIX"
sudo mv "$PREFIX.new" "$PREFIX"
sudo mkdir -p "$(dirname "$LINK")"
sudo ln -sfn "$PREFIX/bin/qpwgraph" "$LINK"

report
[ "$(command -v qpwgraph)" = "$LINK" ] \
    || die "installed, but PATH finds $(command -v qpwgraph) before $LINK: the rig would not start $VERSION"
echo "done: the rig's next start runs qpwgraph $VERSION. apt's $(version_of "$APT_QPWGRAPH" || true)" \
     "is still at $APT_QPWGRAPH; $me --revert goes back to it."
