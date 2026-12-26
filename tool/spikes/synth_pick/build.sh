#!/usr/bin/env bash
# Build the synth pick's spike plugins (#289) into DIR:
#
#   tool/spikes/synth_pick/build.sh DIR
#
#   DIR/spike-midiplay.lv2       a scripted MIDI player (midiplay.c): six channels,
#                                notes and pitch bends, in Sushi's offline frontend
#   DIR/spike-ksvoice.lv2        a plucked string of our own (ksvoice.c), one per
#                                MIDI channel, its strings also fed from its audio
#                                input (#290)
#   DIR/spike-ksvoice-midi.lv2   the same strings with no audio input (ksvoice.c
#                                with -DKS_MIDI_ONLY), the one a synth channel can
#                                lead with (#286)
#
# string-machine and the other #166 builds come from
# ../synth_research/build_extras.sh. Needs gcc and lv2-dev.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -m "${1:?usage: build.sh DIR}")
mkdir -p "$out"
# name, its source, and its compiler flags
for plugin in "midiplay midiplay.c" "ksvoice ksvoice.c" "ksvoice-midi ksvoice.c -DKS_MIDI_ONLY"; do
    read -r name source flags <<<"$plugin"
    bundle="$out/spike-$name.lv2"
    mkdir -p "$bundle"
    gcc -O2 -Wall -Wextra -fPIC -shared ${flags:-} -o "$bundle/$name.so" "$here/$source" -lm
    cp "$here/$name.ttl" "$bundle/$name.ttl"
    cat > "$bundle/manifest.ttl" <<TTL
@prefix lv2: <http://lv2plug.in/ns/lv2core#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
<urn:sushi-rig:spike:$name> a lv2:Plugin ; lv2:binary <$name.so> ; rdfs:seeAlso <$name.ttl> .
TTL
done
echo "built into $out: $(ls "$out" | tr '\n' ' ')"
