**Some of MIDI's open questions are answered without the pickup.** Of
midi.md's open list, these needed neither the pickup nor the rig, and are
answered now. Neither mda synth keeps the strings' bends apart. JX10 bends
every note with a bend on any channel. DX10 also ignores the channel, and
applies a bend only to a note as it starts. A Program Change to JX10 changes
a held note's sound to that program's, and nothing tells the host, so the
knobs keep the old program's values. Both were read in mda-lv2's source and
shown by running each plugin through lilv, with the MIDI bytes Sushi's LV2
wrapper writes (`tests/test_synth_midi_events.py`). Sushi 1.3.0 loads a
track with an audio input and keyboard connections, and passes its audio
untouched (`tests/test_audio_and_midi_track_sushi.py`, offline). Its
handling of the calls behind a pedal assigned live is shown, on its dummy
frontend, by the existing `tests/test_cc_siblings_sushi.py`. Its MIDI
mappings do not clamp a value, which its source shows, so a mapping cannot
be stretched to fit a pedal's travel. The keyboard connections' routing was
read again in the source. What is left needs the pickup or the rig, and
each item now names its step of the pickup day. Nothing the rig does
changed. Not heard: none of it has reached a synth over MIDI, since no
Sushi here has a MIDI input. The agent's page and docstrings no longer
call the live CC calls and Sushi's list of mappings unverified, since a
real Sushi 1.3.0 shows both; they say only that a CC on the wire hasn't
been heard. The pickup day's Program Change step now says what to expect
from JX10. *(2026-12-27)*
