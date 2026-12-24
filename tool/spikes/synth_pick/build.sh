#!/usr/bin/env bash
# Build the synth pick's two spike plugins (#289) into DIR:
#
#   tool/spikes/synth_pick/build.sh DIR
#
#   DIR/spike-midiplay.lv2   a scripted MIDI player (midiplay.c): six channels,
#                            notes and pitch bends, in Sushi's offline frontend
#   DIR/spike-ksvoice.lv2    a plucked string of our own (ksvoice.c), one per
#                            MIDI channel
#
# string-machine and the other #166 builds come from
# ../synth_research/build_extras.sh. Needs gcc and lv2-dev.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -m "${1:?usage: build.sh DIR}")
mkdir -p "$out"
for name in midiplay ksvoice; do
    bundle="$out/spike-$name.lv2"
    mkdir -p "$bundle"
    gcc -O2 -Wall -Wextra -fPIC -shared -o "$bundle/$name.so" "$here/$name.c" -lm
    cp "$here/$name.ttl" "$bundle/$name.ttl"
    cat > "$bundle/manifest.ttl" <<TTL
@prefix lv2: <http://lv2plug.in/ns/lv2core#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
<urn:sushi-rig:spike:$name> a lv2:Plugin ; lv2:binary <$name.so> ; rdfs:seeAlso <$name.ttl> .
TTL
done
echo "built into $out: $(ls "$out" | tr '\n' ' ')"
