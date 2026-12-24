# The iD14's volume fix: doctor's `id14-volume` fixtures (#136)

**Written, not captured.** Nothing here was taken from the laptop. Each file
is built to the documented shape of what `doctor.id14_now` reads, and the
check's tests say so. Replace them with captures (below) when Sonny next has
the iD14 attached.

- `amixer-cget-0db.txt`, `amixer-cget-83.txt`: `amixer -c 1 cget
  name='Speaker Playback Volume'` at 0 dB and at 83 (-44 dB). Only the
  `  : values=…` line is evidenced: the 12 Nov spike parsed the real output
  with that pattern (`tool/spikes/live_rig/stereo_check.py`,
  `speaker_volume`), and its log (`stereo-check-log.jsonl`) has the values
  it found, 127 and 83 among them. The `numid=`, `; type=` and `| dBminmax`
  lines are amixer's usual layout, not seen here. The `numid` is a guess.
- `pw-dump-id14-device.json`: the iD14's `PipeWire:Interface:Device` object
  with the rule's `api.alsa.soft-mixer = true` on it. The committed capture
  (`../pw-dump-rig.json`) kept nodes and ports alone, so no device of the
  laptop's has been seen. Its id (233) and `device.name` match what the
  capture's nodes say of their device (`device.id`, and the name the rule
  matches); the other props are pw-dump's usual ones for an ALSA card.
  Whether the rule's prop appears on the device at all is the one thing the
  check rests on that is not known: the capture's nodes do not carry it.

## Capturing the real ones (about two minutes, rig down or up)

Turn the monitors down first: the second step drops the right side 44 dB
and the last puts it back to full.

With the iD14 plugged in:

```bash
mkdir -p /tmp/id14 && cd /tmp/id14
amixer -c iD14 cget name='Speaker Playback Volume' > amixer-cget-0db.txt
grep ': values=' amixer-cget-0db.txt
```

That must say `: values=127,127,127,127`. If it says anything else, stop
here and send that one file: the fix has slipped, which is what the check
is for, and the rest would hide it. If it does, go on:

```bash
amixer -c iD14 cset name='Speaker Playback Volume' 83,83,83,83 > /dev/null
amixer -c iD14 cget name='Speaker Playback Volume' > amixer-cget-83.txt
amixer -c iD14 cset name='Speaker Playback Volume' 127,127,127,127 > /dev/null
pw-dump | python3 -c 'import json,sys; print(json.dumps([o for o in json.load(sys.stdin) if o.get("type") == "PipeWire:Interface:Device" and "iD14" in json.dumps(o)], indent=2))' > pw-dump-id14-device.json
amixer -c iD14 cget name='Speaker Playback Volume' | grep ': values='
```

The last line must say `: values=127,127,127,127`: the control is put back
to 0 dB before you play, and nothing is stored (no `alsactl store`), so a
replug restores the saved 0 dB anyway. Send the three files, after a look at the
device file: it holds whatever PipeWire states of the card, which has not
been seen here.
Then `sushi-rig doctor` with the control at 83 by hand is #136's other
"done" check: it should name `id14-volume` as a fault and give the fix.
