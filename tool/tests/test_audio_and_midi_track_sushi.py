"""One track taking audio and MIDI at once, in Sushi 1.3.0 (#290; midi.md,
"Open until the pickup is here").

A synth channel needs no audio input, but a plugin that plays from both the
guitar's sound and the pickup's notes would sit on a track that has both. In
Sushi's source a track's audio inputs and its track connections are set
apart (the config's `tracks[].inputs` and `midi.track_connections`). Here a
track with an audio input, a plain gain on it, and six keyboard connections
on Sushi's second MIDI input (one a string, as a synth channel has them)
loads, and its audio comes out sample for sample as the same track's with
no connections. What reaches it over MIDI is not shown: offline, Sushi has
no MIDI input (a NullMidiFrontend), so that is heard on the rig (the pickup
day's step 16).

Slow, as every test that starts a Sushi: CI's rig container runs it.
"""

from __future__ import annotations

import copy
import json
import subprocess

import pytest

from sushi_rig.paths import checkout_root

ROOT = checkout_root()
SUSHI = ROOT / "sushi"
RATE = 48000


def config(connections: bool) -> dict:
    return {
        "host_config": {"samplerate": RATE, "midi_inputs": 2},
        "tracks": [{
            "name": "guitar", "channels": 1,
            "inputs": [{"engine_channel": 0, "track_channel": 0}],
            "outputs": [{"engine_channel": 0, "track_channel": 0}],
            "plugins": [{"uid": "sushi.testing.gain", "name": "gain", "type": "internal"}]}],
        "midi": {"track_connections": [{"port": 1, "channel": c, "track": "guitar", "raw_midi": False}
                                       for c in range(6)] if connections else []},
        "initial_state": [],
    }


@pytest.mark.slow
@pytest.mark.skipif(not SUSHI.is_file(), reason="needs ./sushi")
def test_a_track_with_an_audio_input_takes_keyboard_connections_and_its_audio_is_untouched(tmp_path):
    np = pytest.importorskip("numpy")
    from sushi_rig import signals
    from sushi_rig.render import sushi_argv
    from sushi_rig.verify import sushi_env

    t = np.arange(RATE) / RATE
    tone = 0.3 * np.sin(2 * np.pi * 220 * t)
    signals.write_wav(tmp_path / "in.wav", np.stack([tone, tone], axis=1), RATE, subtype="float32")
    out = {}
    for name, connections in (("both", True), ("audio", False)):
        (tmp_path / f"{name}.json").write_text(json.dumps(copy.deepcopy(config(connections))))
        argv = sushi_argv(tmp_path / f"{name}.json", tmp_path / "in.wav", tmp_path / f"{name}.wav", str(SUSHI))
        result = subprocess.run(argv + ["-L", str(tmp_path / f"{name}.log")], cwd=ROOT, env=sushi_env(ROOT),
                                capture_output=True, text=True, timeout=120)
        assert result.returncode == 0, result.stderr[-2000:]
        out[name] = signals.read_wav(tmp_path / f"{name}.wav").samples
    log = (tmp_path / "both.log").read_text()
    assert log.count('Connected MIDI port "1" to track') == 6, "one for each string's channel"
    assert np.sqrt((out["audio"][:, 0] ** 2).mean()) > 0.2, "the guitar came through"
    assert np.abs(out["both"] - out["audio"]).max() == 0.0, "the connections changed what the track's audio does"
