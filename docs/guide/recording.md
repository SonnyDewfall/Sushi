# Recording

The rig can record what you play, straight from the page. A **take** is one
recording. It is saved as a folder holding a sound file for each channel, the
mix you heard, and a copy of the rig's files.

The page calls a take's sound files **stems**.

Recording is on the **RECORD** plate, at the foot of the desk's left column
(under the tuner on a phone), and works in Play and in Edit.

<img src="img/recording.png" alt="The RECORD plate while recording: the Stop key lit red, and beside it Recording · take 01, the time 0:47, a meter for each of the five stems, and 5 stems · 9 h left" width="420">

## Record a take

1. Start a rig, if one is not playing
   ([Getting started](getting-started.md)).
2. Look at the **RECORD** plate. Beside **Record** it says **Ready** and the
   take's number, such as **Ready · take 03**: the take will be named after
   the rig, the day and that number, such as
   `electric-clean-2026-11-14-take-03`. Hover over **Record** for the whole
   name. Under the time, **5 stems** is how many sound files it will write;
   hover over it for their names, for example
   `board.wav, board-dry.wav, vocal.wav, vocal-dry.wav, master.wav`.
3. Press **Record**. The key turns red and reads **Stop**, and the plate says
   **Recording** and the take's number, with a running clock.
4. Play. Beside the clock there is a **meter** for each stem: the bar is how
   loud it is. A meter that turns **red** clipped: that input is too hot.
   Turn its gain down on the interface and record again.
5. Press **Stop**. There is no second question, because stopping loses
   nothing. It is the take's Stop, not the rig's: the rig plays on.

**Recorded** and the take's name, on the message line, gives the verdict;
hover over it for the take's folder and the rest: the length, whether the take
is whole, how many stems, and whether any sound was dropped. If the take has
problems, the message is red, and stays in **Messages** with them.

The plate is then **Ready** for the next take, its number one more.

## How much room is left

On the **RECORD** plate, **9 h left** (or **50 min left**) is how long a take
of the stems it would record now fits in the space left on the disk the takes
go to. Hover over it for the free space and how much a second of take takes.
It turns yellow under an hour and red under ten minutes. **Space unknown**
means the disk could not be read; hover over it for why (most often, the drive
the takes go to is not plugged in).

## Play or save a take

Press the **RECORD** plate's well (the take's state, its time and meters).
The **Takes** tab opens over the rack. Under **Takes**, choose a take (the
newest is chosen for you); each of its stems has a player and **Save**, which
downloads the file. **Read again** reads the takes afresh. This works on a
phone too, and in Play.

## Find your takes

Takes go in a folder called `sushi-rig-takes` in your home folder on the rig's
laptop, one folder for each take. The **Takes** tab names the folder under
**Folder**.

On the laptop itself, **Open folder**, beside it, opens the folder in the
laptop's file manager. It works only when the page is open on the laptop at
`localhost` (or `127.0.0.1`): on a phone, or on the laptop by its network
address, it is faded, and pressing it says **Not here** on the message line. If the laptop has nothing that opens folders
(`xdg-open` or `gio`), the line says so and gives the folder's path.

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

- **A take is named** after the rig, the day, and a take number: the third
  take of `electric-clean` on 14 November is
  `electric-clean-2026-11-14-take-03`. The page does not name takes any other
  way.
- **The number is one more than the highest so far** for that rig on that day,
  counting takes that were moved to `_archive`. So numbers run in the order you
  played, and a gap is never filled; but if you delete the newest take, the
  next one gets its number.
- A take never replaces another take.
- Takes named the older way, `take-` and a date and time, or by a name typed
  on the page before the desk, are still listed and still work.

## Things that may surprise you

- **Stopping the rig, switching rigs or changing the amp's model while
  recording finishes the take first** (not yet tried on the rig). The take is
  kept, up to that moment.
- **Nothing records in live mode.** Live mode is recording off for the night,
  with the sound unchanged. While it is on, **RECORD** reads **Live mode**,
  its key is held, and hovering over it says **Live mode is on: takes are
  off**. If the rig has no recorder running at all, it reads **No
  recorder** instead, as it would with live mode off. It stays on through stopping and starting the rig, and through a
  reboot. **Live**, at the top of the set-up screens, turns it off
  ([Playing live](playing-live.md#live-mode)). In a terminal on the laptop,
  `curl localhost:8029/live-mode` says whether it is on, and
  `curl -X POST localhost:8029/live-mode -d '{"live": false}'` turns it off
  ([the agent](../reference/agent.md#live-mode)).
- **Recording needs a rig started the way the page starts one.** A rig started
  from a terminal in an older way cannot be recorded here: the plate says
  **Old run**, and hovering over it says why.
- **Muting does not stop a take.** **Mute** silences the monitors; every
  channel goes on being recorded.
- **The meters, the room left and the takes' players have not been tried on
  the rig yet**, nor on a phone's own browser: they are tested in Chromium
  against a stand-in for the recorder and its sound.
- **Open folder has not been tried on the rig's desktop yet.** If it says the
  opener failed, open the folder named in the **Takes** tab by hand.
- Takes have been recorded from the page on the rig with a one-channel rig and
  with a two-channel one, guitar and vocal, whose `master.wav` was listened
  back.

## If something goes wrong

- **Record is faded and the plate says why in a word or two**, such as
  **No rig**, **No recorder** or **Not answering**. Hover over it for the
  reason. Most often no rig is running. The **Record** lamp is red while a rig
  is up and nothing can be recorded, except in live mode, which you chose:
  then it is dark. It is still red in live mode if the laptop could not
  save that live mode is on, or if the rig has no recorder running at all.
- **The line starts "Not recording".** The take did not start; hover over it
  for the reason.
- **The verdict names a problem.** For the full story, run this in a terminal,
  with the take's name:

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
