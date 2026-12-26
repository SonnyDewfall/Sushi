# Mixing

Mixing here means two things: how loud each channel is against the others, and
how loud the whole rig is. Each channel has a fader in the **MIX** plate, and there is one
**MASTER** fader for everything.

A **channel** is one input with its own effects: the guitar is one channel, a
microphone is another.

## Where the faders are

- **MASTER** is a plate of its own in the top row of the desk: a fader
  across, with its level beside it.
- Each channel's fader is in the **MIX** plate, at the right of the desk: a
  strip for each channel, its name at the top, the fader upright, its level
  in a box under it, and **More** at the foot. Two strips are in sight; a rig
  with more channels scrolls the plate sideways, and its head says how many
  are out of sight, such as **+1 more**.

On a phone **MASTER** is beside **LOAD**, near the top, and the **MIX** plate
is at the foot of the page. They are the same faders on every device: move
one and it moves everywhere within a second.

Pressing a channel's name in the **MIX** plate opens that channel's tab in
the rack ([Shaping a sound](shaping-a-sound.md#pick-the-channel-to-work-on));
moving its fader does not.

## Set a volume

1. Find the fader.
2. Move it in any of these ways:
   - **Drag** it. Take it by its cap and it follows by as far as you move;
     press elsewhere on it and the cap jumps there. It settles on whole
     numbers of dB as you pass them.
   - **Type**: click the level beside it, type a value and press Enter. You
     can type `-6`, `-6 dB`, or `mute`, `off` or `-inf` for silence.
   - **Scroll** over it with the wheel or trackpad. Each notch is half a dB;
     hold Shift for finer. Rest the pointer on it for a moment first, so a
     scroll of the page that passes over it does not move it.
   - **Keys**: press the fader, then use the arrow keys for half a dB (with
     Shift, a twentieth), Page Up and Page Down for 5 dB, Home for silence
     and End for the top.

The fader runs from **−∞** (silent) at the bottom, then from −60 dB up to
+6 dB for a channel, and up to **0.0 dB for MASTER**. At **0.0 dB** nothing is
added or taken away.

The volumes never ask you to confirm. **MASTER** works in Play and in Edit,
so it is always there to reach for. The channels' faders are held in Play,
so a hand that knocks one mid-song changes nothing: go into Edit to move them
([Play and Edit](playing-live.md#play-and-edit)). While **Mute** holds,
**MASTER** is greyed, and moving it sets the level that comes back when
Mute all is released.

## What each one changes

- A channel's fader is how much of that channel goes into the mix. It
  comes after the channel's effects, so it does not change how hard the sound
  hits them.
- **MASTER** is the level of the finished mix, on its way to the monitors.

Adding, taking out or moving a plugin dips the whole mix for a moment, a few
hundredths of a second, and brings it back to where **MASTER** was; the fader
does not move. If you move **MASTER** during the dip, your level wins. See
[Shaping a sound](shaping-a-sound.md#the-short-dip-when-the-chain-changes).

Every rig's master ends with a **limiter**, a safety net the rig always has:
below −1 dBFS it does not touch the sound at all, and above it, it pulls a
sudden loud peak (a feedback squeal, a pedal stamped on at full) back toward
full scale. It is not a wall: something very loud still gets through, louder
than full scale, and at extreme levels it may not turn it down at all (it can
even come out louder than it went in). It is a net for an accident, not a
reason to play into it. You cannot turn it off, move it or
change it from the page; the rack's **Master** tab shows it as the **Limiter**,
at the foot, with its ceiling.
That is also why **MASTER stops at 0.0 dB**: it comes after the limiter, so
turning it up past 0 would turn up what the limiter let through. To make the
mix louder, raise the channels' volumes instead. A rig started before the
limiter came in may still have **MASTER** above 0 dB: its fader says "over the
top", scrolling or pressing up does nothing, and the first move down, or any
add, removal or move of a plugin, brings it to 0 dB.

The rack's **Master** tab holds the master's own plugins, the chain the
finished mix passes through before the limiter. Its volume is the **MASTER**
fader.

Like any other change, a volume can be taken back with **Undo** (at the right of
the message line; one drag is one step) and is kept only
when you save: see [Saving and going back](saving.md).

## Things that may surprise you

- **A recording's channel files ignore the channel volumes.** Each channel is
  recorded as its effects left it, before its fader. Only the mix file follows
  your faders. See [Recording](recording.md).
- **A fader a pedal rides cannot be moved.** Touch it and the line says
  **Pedal sets it**: a pedal is set up to ride or fade that channel, and it
  would undo whatever you set. See
  [Playing live](playing-live.md#pedals).
- **The faders show "—" and will not move** when no rig is running.
- The channel volumes have been mixed with on the rig, on the page before
  the desk. The desk's **MIX** and **MASTER** faders have been tried only
  against a stand-in.

## If something goes wrong

- **You hear nothing from one channel.** Check its fader is not at −∞, and
  that none of its plugins is doing the silencing: bypass them one at a time.
- **You hear nothing at all.** Check **MASTER**, then see
  [When something's wrong](troubleshooting.md).
- **The line says "Edit first".** The channels' faders are held in Play: see
  [Play and Edit](playing-live.md#play-and-edit).
- **The line starts "Not changed".** The agent refused the change; hover over
  it, or press it to open **Messages**, for why.
