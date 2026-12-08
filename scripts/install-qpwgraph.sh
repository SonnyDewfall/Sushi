#!/usr/bin/env bash
# Build qpwgraph 1.0.5 from source and make it the one the rig starts, or put
# the rig back on the distribution's (#321).
#
#   scripts/install-qpwgraph.sh            build, install, switch to 1.0.5
#   scripts/install-qpwgraph.sh --revert   back to apt's qpwgraph (0.9.9-1)
#   scripts/install-qpwgraph.sh --yes      apt asks nothing (it still refuses
#                                          to upgrade anything; see below)
#   scripts/install-qpwgraph.sh --allow-upgrades   let apt upgrade what the
#                                          build packages need newer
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
# /opt/qpwgraph-1.0.5, and /usr/local/bin/qpwgraph is a link to its binary.
# /usr/local/bin is expected to come before /usr/bin, as it does in Ubuntu's
# default PATH and the systemd user manager's; each run ends by saying which
# qpwgraph PATH finds, and which one the running agent's PATH finds. apt's
# 0.9.9 must be installed (it is what --revert goes back to) and stays at
# /usr/bin/qpwgraph, untouched. --revert removes the link and
# /opt/qpwgraph-1.0.5 (and what an interrupted run left beside it), and only
# what carries this script's BUILT-FROM file.
#
# The build packages and upgrades. Each -dev package needs its library at the
# same version (libpipewire-0.3-dev needs libpipewire-0.3-0t64 at its own
# version, libasound2-dev libasound2t64, Qt's likewise), so when the archive
# is newer than the machine, installing them upgrades PipeWire, ALSA or Qt as
# a side effect. The script asks apt first (`apt-get -s`), and if anything
# already installed would be upgraded or removed it lists it and stops:
# upgrade the system on another occasion, try the rig, then run this again.
# --allow-upgrades goes ahead with upgrades (never with removals) after
# listing them; --yes does not.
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
# Needs network (github.com). Beyond the build packages (new ones only,
# unless --allow-upgrades), nothing here installs or changes PipeWire,
# WirePlumber, their configuration, the machine files or the patchbays, and
# a qpwgraph that is running is left running: the rig's next start stops it
# and starts the one PATH finds.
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

revert=0 yes=() allow_upgrades=0
for arg in "$@"; do
    case $arg in
        --revert) revert=1 ;;
        --yes) yes=(-y) ;;
        --allow-upgrades) allow_upgrades=1 ;;
        -h|--help) sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) die "unknown argument $arg (try --help)" ;;
    esac
done
[ "$(id -u)" -ne 0 ] || die "run this as yourself, not as root: it builds as you and uses sudo where it must"

# The first line a qpwgraph binary's `--version` prints ("qpwgraph 1.0.5"),
# whole, so a "1.0.5 [HEAD]" is seen as such. It prints to stderr and exits
# 1; the offscreen platform needs no display, and a UTF-8 locale keeps Qt's
# locale warning from coming first.
version_line() {
    local out
    out=$(LC_ALL=C.UTF-8 QT_QPA_PLATFORM=offscreen "$1" --version 2>&1 || true)
    head -n 1 <<<"$out"
}
version_of() { local line; line=$(version_line "$1"); echo "${line#qpwgraph }"; }

# What this script installed carries BUILT-FROM, which it writes; nothing
# else under these names is removed.
ours() { [ -f "$1/BUILT-FROM" ] && grep -q '^qpwgraph v' "$1/BUILT-FROM"; }
# The link is this script's if it points into its prefix, or into the copy
# kept aside while a reinstall swaps the prefix.
our_link() {
    [ -L "$LINK" ] || return 1
    case $(readlink "$LINK") in
        "$PREFIX/bin/qpwgraph"|"$PREFIX.old/bin/qpwgraph") return 0 ;;
        *) return 1 ;;
    esac
}
# Replace the link in one rename, so it never points at nothing.
point_link() {
    sudo ln -sfn "$1" "$LINK.tmp"
    sudo mv -fT "$LINK.tmp" "$LINK"
}

# The PATH of the agent that is running, read from its process, if there is
# one: the systemd service's main pid, or the pid the agent wrote in
# $XDG_RUNTIME_DIR/sushi-rig/agent.json (sushi_rig/agent_client.py).
agent_pid() {
    local pid file
    pid=$(systemctl --user show -p MainPID --value sushi-rig-agent.service 2>/dev/null || true)
    if [ -n "$pid" ] && [ "$pid" != 0 ] && [ -r "/proc/$pid/environ" ]; then
        echo "$pid"; return
    fi
    file=${XDG_RUNTIME_DIR:-$HOME/.cache}/sushi-rig/agent.json
    pid=$(sed -n 's/.*"pid": *\([0-9][0-9]*\).*/\1/p' "$file" 2>/dev/null || true)
    if [ -n "$pid" ] && [ -r "/proc/$pid/environ" ]; then
        echo "$pid"
    fi
}

# Which qpwgraph a fresh lookup finds, as the rig's next start will, and what
# it says it is. Then what the agent's PATH finds: the running agent's own,
# or the systemd user manager's when no agent runs; left in `agent_finds`
# (empty when there was nothing to ask).
agent_finds=""
# Whether the agent's PATH finds $1 too (or could not be asked); said, and
# false, when it finds another.
agent_agrees() {
    if [ -z "$agent_finds" ] || [ "$agent_finds" = "$1" ]; then return 0; fi
    echo "WARNING: the agent's PATH finds $agent_finds, not $1, so a rig the agent starts" \
         "would run that one. Restart the agent from a shell or service whose PATH finds $1."
    return 1
}
report() {
    local found
    hash -r
    found=$(command -v qpwgraph || true)
    [ -n "$found" ] || die "no qpwgraph on PATH ($PATH)"
    echo "qpwgraph on PATH: $found -> $(readlink -f "$found"), version $(version_of "$found")"
    local agent where path
    agent=$(agent_pid)
    if [ -n "$agent" ]; then
        where="the running agent's PATH (pid $agent)"
        path=$(tr '\0' '\n' < "/proc/$agent/environ" | sed -n 's/^PATH=//p')
    else
        where="the systemd user manager's PATH (no agent running; a service-started one gets this)"
        path=$(systemctl --user show-environment 2>/dev/null | sed -n 's/^PATH=//p' || true)
    fi
    agent_finds=""
    if [ -n "$path" ]; then
        found=$(PATH=$path command -v qpwgraph || true)
        echo "$where finds: ${found:-no qpwgraph}"
        agent_finds=${found:-none}
    else
        printf '%s\n' "no agent running and no systemd user manager to ask; check the agent's PATH once it runs: tr '\0' '\n' < /proc/<its pid>/environ | grep ^PATH"
    fi
    local pid
    for pid in $(pgrep -x qpwgraph || true); do
        echo "a qpwgraph is running (pid $pid, $(readlink "/proc/$pid/exe" 2>/dev/null || echo '?'));" \
             "the rig's next start replaces it"
    done
}

[ -x "$APT_QPWGRAPH" ] || die "$APT_QPWGRAPH is not there, and it is what --revert goes back to:" \
    "sudo apt install qpwgraph first, then run this again"

# Refuse before anything is removed if a name this script uses holds
# something it did not make.
for dir in "$PREFIX" "$PREFIX.new" "$PREFIX.old"; do
    if [ -e "$dir" ] && ! ours "$dir"; then
        die "$dir has no BUILT-FROM of this script's: not made by it, left alone"
    fi
done
if { [ -e "$LINK" ] || [ -L "$LINK" ]; } && ! our_link; then
    die "$LINK is not this script's link (it points at $(readlink "$LINK" || echo 'nothing: not a link')): left alone"
fi

if [ "$revert" -eq 1 ]; then
    if [ -L "$LINK" ]; then
        echo "removing $LINK"
        sudo rm -f "$LINK"
    fi
    if [ -L "$LINK.tmp" ]; then sudo rm -f "$LINK.tmp"; fi
    for dir in "$PREFIX" "$PREFIX.new" "$PREFIX.old"; do
        if [ -d "$dir" ]; then
            echo "removing $dir"
            sudo rm -rf "$dir"
        fi
    done
    report
    [ "$(command -v qpwgraph)" = "$APT_QPWGRAPH" ] \
        || die "PATH still finds $(command -v qpwgraph), not $APT_QPWGRAPH"
    if agent_agrees "$APT_QPWGRAPH"; then
        echo "reverted: the rig starts apt's qpwgraph $(version_of "$APT_QPWGRAPH")."
    else
        echo "reverted, but the agent's PATH does not find apt's (above)."
    fi
    echo "The build packages are still installed: ${BUILD_DEPS[*]}"
    exit 0
fi

[ ! -e "$PREFIX.old" ] || die "$PREFIX.old is left from a run that was stopped mid-way:" \
    "run $me --revert, then install again"

missing=()
for pkg in "${BUILD_DEPS[@]}"; do
    dpkg-query -W -f='${Status}' "$pkg" 2>/dev/null | grep -q '^install ok installed$' \
        || missing+=("$pkg")
done
if [ "${#missing[@]}" -gt 0 ]; then
    # What apt would do, asked first: `Inst pkg [old] (new ...)` is an upgrade
    # of an installed package, `Inst pkg (new ...)` a new one, `Remv` a removal.
    plan=$(LC_ALL=C apt-get -s install --no-install-recommends "${missing[@]}" 2>&1) \
        || { echo "$plan" >&2; die "apt cannot install the build packages (above)"; }
    upgrades=$(sed -n 's/^Inst \([^ ]*\) \[\([^]]*\)\] (\([^ ]*\).*/  \1 \2 -> \3/p' <<<"$plan")
    removals=$(sed -n 's/^Remv \([^ ]*\).*/  \1/p' <<<"$plan")
    if [ -n "$removals" ]; then
        die "installing the build packages would remove:"$'\n'"$removals"$'\n'"refusing; nothing was installed"
    fi
    if [ -n "$upgrades" ]; then
        echo "installing the build packages would upgrade these installed packages" \
             "(a -dev package needs its library at its own version):"
        echo "$upgrades"
        if [ "$allow_upgrades" -eq 0 ]; then
            die "refusing, so the rig changes one thing at a time; nothing was installed." \
                "Upgrade the system on another occasion (sudo apt upgrade), check the rig," \
                "then run this again; or pass --allow-upgrades to take them with the build packages"
        fi
        echo "--allow-upgrades: going ahead with them"
    fi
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
[ "$(version_line "$staged/bin/qpwgraph")" = "qpwgraph $VERSION" ] \
    || die "the built binary says \"$(version_line "$staged/bin/qpwgraph")\", not \"qpwgraph $VERSION\""
printf 'qpwgraph %s, commit %s, from %s\ncmake %s\n' \
    "$TAG" "$COMMIT" "$REPO" "${CMAKE_OPTIONS[*]}" > "$staged/BUILT-FROM"

echo "installing $PREFIX and linking $LINK to it"
sudo rm -rf "$PREFIX.new"
sudo cp -a "$staged" "$PREFIX.new"
sudo chown -R root:root "$PREFIX.new"
sudo chmod -R u=rwX,go=rX "$PREFIX.new"
sudo mkdir -p "$(dirname "$LINK")"
# A reinstall: a copy of the old prefix is kept aside and the link pointed at
# it while the prefix is replaced, so the link never points at nothing.
if [ -d "$PREFIX" ]; then
    sudo cp -a "$PREFIX" "$PREFIX.old"
    if [ -L "$LINK" ]; then point_link "$PREFIX.old/bin/qpwgraph"; fi
    sudo rm -rf "$PREFIX"
fi
sudo mv "$PREFIX.new" "$PREFIX"
point_link "$PREFIX/bin/qpwgraph"
sudo rm -rf "$PREFIX.old"

report
[ "$(command -v qpwgraph)" = "$LINK" ] \
    || die "installed, but PATH finds $(command -v qpwgraph) before $LINK: the rig would not start $VERSION"
if agent_agrees "$LINK"; then
    echo "done: the rig's next start runs qpwgraph $VERSION."
else
    echo "installed, but the agent's PATH does not find it (above)."
fi
echo "apt's $(version_of "$APT_QPWGRAPH") is still at $APT_QPWGRAPH; $me --revert goes back to it."
