# When something's wrong

What to check when there is no sound, what to do after an update, and how to ask
the rig what it thinks is wrong.

One habit helps with all of it: **read the top of the page**. When the rig
refuses to do something, the message line under the top row says so; when a
part of it stops, a lamp on the **STATUS** plate turns red and the line says
which. Each is a word or two; hover over it for the rest, usually with what to
do next, or press the line to open **Messages**, which has all of it, whole,
with what was said before.

## No sound

Work down this list. Stop at the first thing that is wrong.

1. **Is a rig up?** Look at the **RIG** plate. If it reads **Off**, start one
   ([Getting started](getting-started.md)). If it reads **Not answering**,
   see [The page says "Not answering"](#the-page-says-not-answering).
2. **Is a lamp red?** If a part of the rig has stopped, the lamp and the line
   say which. See
   [A part of the rig has stopped](#a-part-of-the-rig-has-stopped).
3. **Is it muted?** **Mute** lit red, and **MASTER** greyed, mean everything
   is muted: press **Mute** ([Playing live](playing-live.md#mute)).
4. **Are the volumes up?** Check **MASTER** and each channel's fader in the
   **MIX** plate. Silence shows as **−∞** ([Mixing](mixing.md)).
5. **Is an effect swallowing the sound?** Switch the channel's plugins off
   one at a time with their lights
   ([Shaping a sound](shaping-a-sound.md)).
6. **Is it the interface?** Check its monitor knob, the cables, and that the
   guitar's input gain is up. Sound from one side only is its own problem: see
   [The audio interface](audio-interface.md).
7. **Did the start warn you?** If a connection between the interface and the
   rig could not be made, or the amp did not come up, the **Links** or
   **Amp** lamp is red. Hover over it, and open **Messages** for what the
   start said. Stop the rig and start it again.
8. **Ask the rig.** Run `sushi-rig doctor` (below).

## After an update

When the project is updated (after a `git pull`), **the agent keeps running the
old code until it is restarted.** The page picks up its new files as soon as you
reload it, so until the agent is restarted the two can disagree, and buttons may
fail or behave oddly.

To restart cleanly:

1. Save anything you want to keep ([Saving and going back](saving.md)).
2. Stop the rig: **Stop** on the **RIG** plate, and **Stop** again when it
   asks **Sure?**.
3. In the terminal where the agent is running, press Ctrl+C. Then start it
   again:

   ```bash
   sushi-rig agent
   ```

   (Use `sushi-rig agent --phone` if you use your phone, as in
   [Getting started](getting-started.md#use-your-phone-as-well).)
4. Reload the page, and start the rig again.

You can restart the agent without stopping the rig, and the rig keeps playing.
But the new agent did not start that rig, and it shows:

- It does not watch the rig. If a part of the rig stops, **no lamp turns
  red** to tell you.
- **Undo** has nothing to take back (it remembers only what this agent saw),
  and **Save** does not light for changes made before.
- It cannot change the amp's model.

All of that lasts until the rig is next started from the new agent. Stopping
and starting the rig as well, as above, avoids it.

## The page says "Not answering"

The **RIG** plate reads **Not answering** and the **Agent** lamp is red: the
agent has stopped or hung, or the laptop is not reachable from the device you
are on. The rig itself may still be playing. Beside **Not answering** the
plate counts how long ago the agent was last heard, such as **12 s ago**, and
the keys that would change the rig are faded until it answers again, except
**Mute all**, which stays as it was and can still be pressed. The page says
this when the agent has not answered for 15 seconds; before that, from 4
seconds, the plate reads **Slow** with a count, such as **Slow · 6 s**, and the
desk carries on as the agent last said. A busy laptop can be slow for a
moment; a count that keeps going is the agent hung.

- On the laptop, start the agent again: `sushi-rig agent`.
- On a phone, check you are on the same network as the laptop, and that the
  agent was started with `--phone`. Then see [Playing out](playing-out.md#if-the-phone-cannot-reach-the-laptop).

## The page says "refused: … is not a name this agent answers to"

The page opens with that line instead of the rig, or a change says it. The
agent only answers a page opened by the laptop's address
(`http://192.168.1.20:8029/`), `localhost`, the laptop's name, or its name
with `.local`. This stops a web page elsewhere from reading or changing your
rig.

- Open the page by the laptop's address instead: `sushi-rig agent --phone`
  prints it, and the page on the laptop shows it in **Help**, under
  **Phone**.
- If you reach the laptop by another name, such as a VPN's or a proxy's,
  start the agent with that name allowed, the name alone with no `http://`
  or port: `sushi-rig agent --phone --allow-host <that name>`.

## A part of the rig has stopped

The rig is several programs working together: the effects engine, the amp,
the connections between them, and the recorder. If one stops, its lamp on the
**STATUS** plate turns red (**Engine**, **Amp**, **Links** or **Record**), and
the message line says what failed and what to do, such as **Amp exited ·
Stop, then Start**. The connections are kept by the patchbay (qpwgraph): if
it stops, or never starts, the **Links** lamp is red and the line says
**Patchbay exited**, and the sound can stop although everything else looks
up. Hover over the lamp or the line for what that means for
the sound, and where its log is; **Messages** keeps all of it. **Nothing
restarts by itself.** That is on purpose: a rig that quietly patched itself
up could be running wrong without you knowing.

To bring it back, restart the rig from its file: press **Stop** (it asks
**Sure?**: press it again), then **Start**, which starts the same rig again.
That drops changes you have not saved, so press **Save** first if you want
them. After a start that failed, the line says why and what to put right,
such as **Interface not connected · plug it in**; then press **Start** again.

In a terminal, `sushi-rig restart` restarts the rig in one go. It refuses if
you have unsaved changes, and tells you how to go ahead anyway.

A restart takes about five seconds.

## Crackles and dropouts

Look at the **LOAD** plate.

- The percentage is how much of its time budget the rig is using. As it nears
  100% the sound breaks up.
- **xruns** counts dropouts since you opened the page. If it keeps rising,
  they are happening now.

Run `sushi-rig doctor`: it checks the things that have caused this before, such
as another device setting the pace for the sound system. For a closer look at
which part of the rig is using the time, run `sushi-rig top` in a terminal.

## Ask the rig: `doctor`

`doctor` checks whether this laptop is fit to run the rig, and for every
problem it finds, says what to do about it. Run it in a terminal, ideally with
a rig playing, because many of its checks need one:

```bash
sushi-rig doctor
```

Each line starts with one of three words:

- **ok**: checked, and fine.
- **FAULT**: something is wrong. The line under it, starting `->`, says what to
  do.
- **unchecked**: it could not look. That is not a pass. The line under it says
  what it needs in order to check.

Two more commands that help:

- `sushi-rig status` says what is running, and where each part's log is.
- `sushi-rig plugins check` says whether every effect the rigs use can be found.

`doctor` does not check the interface's volume fix
([The audio interface](audio-interface.md)), and nothing checks the sound
itself: that is why the **RIG** plate always says **Unmeasured**.

## Other things you may see

- **"Not changed", "Not moved", "Not saved", "Not started" or "Not switched"
  on the message line.** The agent refused. The reason follows, in a few
  words; hover for all of it.
- **"Edit first" on the message line.** What you pressed is held in Play:
  see [Play and Edit](playing-live.md#play-and-edit).
- **The line says plugins "are not in" a plugins folder, or "cannot be
  loaded from" it** (**Plugins missing · add them**). The rig loads a plugin
  the rig's own plugins folder does not have yet, or has a broken copy of, so
  it was not started, switched to, restarted, reverted or given another rig's
  channel: whatever was playing keeps playing, and a rig file is left as it
  was. Hover over it, or open **Messages**: it names each one and says what to
  run, usually `sushi-rig plugins add` in a terminal on the rig machine, or a
  script under `scripts/` for a plugin no package has. Run it, then try again.
- **"Busy", "Waiting", or a key that reads what the rig is doing**, such as
  **Switching**. The rig is in the middle of starting, stopping or switching.
  Wait for it to finish.
- **The RECORD plate says "No recorder" or "Old run".** See
  [Recording](recording.md).
- **The page shows "The page failed to draw the rig".** Reload the page. If
  this started after an update, restart the agent as in
  [After an update](#after-an-update).

## From a terminal

The page is not the only way in. On the rig's laptop, these work whether or
not the page is open:

- `sushi-rig status`: what is running, and where each part's log is.
- `sushi-rig up <rig>`: start a rig by its name, such as
  `sushi-rig up electric-clean`.
- `sushi-rig down`: stop the rig.
- `sushi-rig restart`: stop the rig and start it again from its file.

A few things that have gone wrong before:

- **`sushi-rig: command not found`.** The command is installed in
  `~/.local/bin`, which is not on the terminal's path. Add it (for bash,
  `export PATH="$HOME/.local/bin:$PATH"` in `~/.bashrc`) and open a new
  terminal.
- **"a rig is already running".** A rig is up already, started from the page,
  another terminal or a pedal. Use that one, or `sushi-rig down` it first.
  The page says **A rig is up already** for the same thing.
- **Sushi run by hand (`./sushi -c …`) stops at once.** It needs `LV2_PATH`
  set to the project's `plugins/` folder, which `sushi-rig up` sets for you:
  see [Plugins](../reference/plugins.md#lv2_path).
- **"process group still has members"**, or **Old rig left · run sushi-rig
  down** on the page. A rig that crashed left programs behind:
  `sushi-rig down` stops them, then start again.

If none of this helps, the detail is in the [reference](../reference/README.md),
starting with [Environment](../reference/environment.md) for the laptop and
[The agent](../reference/agent.md) for what the page's messages mean.
