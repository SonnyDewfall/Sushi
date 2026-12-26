# Recording

The rig can record what you play, straight from the page. A **take** is one
recording. It is saved as a folder holding a sound file for each channel, the
mix you heard, and a copy of the rig's files.

The page calls a take's sound files **stems**.

Recording is on the **stage** screen, and works while the page is **Locked**.

<img src="img/recording.png" alt="The stage screen while recording: the Record bar turned red, reading Recording with the time 0:47, the take name electric_board-2026-11-19-take-01 that the rig gave it, the five stems it is writing, and the Stop button" width="420">

## Record a take

1. Start a rig from the page, if one is not playing
   ([Getting started](getting-started.md)).
2. Open the stage screen: on the laptop, click **Stage** at the top of the
   rack.
3. Look at the box under **Take name**. It already holds the name this take
   will get: the rig, the date and a take number, such as
   `electric-clean-2026-11-14-take-03`. To keep it, leave the box alone. To use
   your own, tap the box and type: the whole name is selected, so typing
   replaces it. Names are lowercase letters, digits, `-` and `_`. On a phone
   the box is too short for most names, so the whole name is also written out
   just under it, take number and all.
4. Look at the small line just above **Record**. It lists the stems this take
   will write, for example
   `5 stems: board.wav, board-dry.wav, vocal.wav, vocal-dry.wav, master.wav`.
5. Tap **Record**. The bar turns red and reads **Recording**, with the take's
   name and a running clock.
6. Play. Under the name there is a **meter** for each stem: the bar is how
   loud it is, the thin mark the loudest it was a moment ago. A meter that
   turns **red** clipped: that input is too hot. Turn its gain down on the
   interface and record again. Hover over a meter for its level in dBFS.
7. Tap **Stop**. There is no second question, because stopping loses nothing.

**Recorded** and the take's name, in the bar under the header, gives the
verdict; hover over it for the take's folder and the rest. If all is well that reads like
`0:47 · Whole · 5 stems · nothing lost`: the length, that the take is whole,
how many stems, and that no sound was dropped. A message like that goes by itself
after about 15 seconds. If not, it is red, and it gives the number of
problems; a red one stays until you close it with **×**,
so a take with problems is never missed. Any of them closes with **×**.

## How much room is left

At the foot of the record bar, **41 h left** (or **50 min left**) is how long
a take of the stems it would record now fits in the space left on the disk
the takes go to. Hover over it for the free space, the folder, and how much a
second of take takes. It turns yellow under an hour and red under ten
minutes. **Space unknown** means the disk could not be read; hover over it for
why (most often, the drive the takes go to is not plugged in).

## Play or save a take

**Takes**, beside the room left, opens the takes under the bar: choose one
(the newest is chosen for you), and each of its stems has a player and
**Save**, which downloads the file. This works on a phone too. On the rack,
**Takes** is under **TAKES** on the right.

## Find your takes

Takes go in a folder called `sushi-rig-takes` in your home folder on the rig's
laptop, one folder for each take. The rack names the folder on the right,
under **TAKES**. The page does not list the takes: look at them in the folder.

On the laptop itself, **Open folder** under it opens the folder in the
laptop's file manager. It is there only when the page is open on the laptop
at `localhost` (or `127.0.0.1`), not on a phone, nor on the laptop by its
network address. If the laptop has nothing that opens folders (`xdg-open` or
`gio`), the page says so and gives the folder's path.

To work with the takes in your recording software, open them from the
folder.

## What is in a take's folder

For a rig with a channel called `guitar` and one called `vocal`, each on its
own input:

| File | What it is |
|---|---|
| `guitar.wav`, `vocal.wav` | Each channel by itself, after its effects, **before its volume fader** |
| `guitar-dry.wav`, `vocal-dry.wav` | Each input exactly as it came into the interface: no amp, no effects |
| `master.wav` | The mix as it went to the monitors, with the channel volumes, the master's effects and the master volume |
| `take.yaml` | Notes about the take: what was recorded and from where, whether it is complete, anything that was lost, and what is known about how the stems line up |
| `config.json`, `rig.yaml` | The rig's files as they stood when you pressed Record |

The stems are named after your channels, so a rig whose one channel is called
`board` gives `board.wav`, `board-dry.wav` and `master.wav`.

**Two channels on the same input share one dry file**, named after the input
instead of a channel. A rig with channels `clean` and `dirty` both listening to
`guitar-in` gives `clean.wav`, `dirty.wav`, one `guitar-in-dry.wav`, and
`master.wav`. It is one guitar, so it is recorded dry once.

Things worth knowing about these files:

- **The channel stems are deliberately without the channel's volume.** Whatever
  the **VOLUME** faders were at, each channel is recorded at the level its
  effects left it, so you can rebalance later. If you want the balance you
  heard, that is `master.wav`.
- **The dry stems are for re-amping**: playing the bare guitar back through a
  different sound later.
- **The stems do not line up exactly, and a take from the page does not yet
  measure by how much.** The dry stems run slightly ahead of the others, by
  about five thousandths of a second. Every stem is written exactly as it was
  captured, and `take.yaml` says in words that the offset was not measured and
  the stems may need lining up by ear.
- **The take's copy of the rig does not include knobs you have turned and not
  saved.** `rig.yaml` is the rig's file as it stood when you pressed Record, and
  `config.json` is what the rig was loaded from when it was started or last
  switched, with the amp as the page last set it. If you want a take to carry the exact sound you played, save before
  you record ([Saving and going back](saving.md)).

## Names

- **The name you are given** is the rig's name, the day, and a take number: the
  third take of `electric-clean` on 14 November is
  `electric-clean-2026-11-14-take-03`. After each take the number in the box
  moves on. When the box is too short to show a whole name, the whole name is
  written out under the box, so the number can always be read.
- **A name you type stays in the box** until you record with it or clear it.
  Empty the box and the given name comes back.
- **The number is one more than the highest so far** for that rig on that day,
  counting takes that were moved to `_archive`. So numbers run in the order you
  played, and a gap is never filled; but if you delete the newest take, the
  next one gets its number.
- A take recorded under the given name never replaces another take.
- Recording under a name you typed that is already used does not overwrite the
  earlier take. The earlier one is moved into a folder called `_archive` inside
  the takes folder, and the bar warns you before you start:
  **Will replace the earlier …, which moves to _archive/…**.
- Takes named the older way, `take-` and a date and time, are still listed and
  still work.
- A name the rules do not allow is refused before the take starts, with the
  rule shown under the box.

## Things that may surprise you

- **Stopping the rig, switching rigs or changing the amp's model while
  recording finishes the take first** (not yet tried on the rig). The take is
  kept, up to that moment.
- **Nothing records in live mode.** Live mode is recording off for the night,
  with the sound unchanged. While it is on, the bar reads **Recording is off**,
  and the line under it says live mode is on. It stays on through stopping and
  starting the rig, and through a reboot. The desk has no switch for it yet:
  in a terminal on the laptop, `curl localhost:8029/live-mode` says whether it
  is on, and `curl -X POST localhost:8029/live-mode -d '{"live": false}'` turns
  it off ([the agent](../reference/agent.md#live-mode)).
- **Recording needs a rig started the way the page starts one.** A rig started
  from a terminal in an older way cannot be recorded here. If the bar reads
  **Recording is off**, the line under it says why.
- **The meters, the room left and the takes' players have not been tried on
  the rig yet**, nor on a phone's own browser: they are tested in Chromium
  against a stand-in for the recorder and its sound. The meters show only
  while a take runs, on the stage screen.
- **Open folder has not been tried on the rig's desktop yet.** If it says the
  opener failed, open the folder named on the rack by hand.
- Takes have been recorded from the page on the rig with a one-channel rig and
  with a two-channel one, guitar and vocal, whose `master.wav` was listened
  back.

## If something goes wrong

- **The bar reads "Recording is off".** Read the reason under it. Most often no
  rig is running.
- **A line headed "Not recording".** The take did not start; the reason
  follows.
- **The verdict names a problem**, or a take in the **TAKES** list has a
  warning. For the full story, run this in a terminal, with the take's name:

  ```bash
  sushi-rig take check ~/sushi-rig-takes/riff-idea
  ```

- **The rig crashed or was killed mid-take.** The take is cut off but not
  lost. This makes its stems readable:

  ```bash
  sushi-rig take repair ~/sushi-rig-takes/riff-idea
  ```

The detail of how takes are stored and checked is in
[Takes](../reference/takes.md).
