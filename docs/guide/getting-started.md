# Getting started

This takes you from a laptop that is switched on to a guitar you can hear:
start the agent, open the page, start a rig.

A **rig** is one saved setup of channels, effects and amp. The **agent** is the
small program that runs the rig and serves the page you control it from. It has
to be running before the page will open.

This guide assumes the laptop is already set up (see
[Environment](../reference/environment.md) if it is not) and that the interface
has had its one-time volume fix (see [The audio interface](audio-interface.md)).

## Start the rig

1. Plug in the interface, with the guitar in its first input and, if you sing,
   the microphone in its second. Turn the monitors or headphones down.
2. Open a terminal and run:

   ```bash
   sushi-rig agent
   ```

   It answers with a line like
   `sushi-rig agent … on http://127.0.0.1:8029  (Ctrl+C to stop)`. Leave that
   terminal open: closing it, or pressing Ctrl+C, stops the agent.
3. In a browser on the laptop, open <http://127.0.0.1:8029/>. This is the
   **desk**. With nothing playing, the **RIG** plate at the top left says
   **Off**, and only the **Agent** lamp is lit.
4. Press **Start**, at the left of the **RIG** plate.
   - If this browser has had a rig up before, its name is beside **Start**,
     and **Start** starts it. Hover over **Start** to see which rig it is.
   - If not, **Start** opens the **Rigs** tab, a list of your rigs. Press
     **Start** beside the one you want.

   To start a different rig from the one shown, press the rig's name in the
   **RIG** plate: that opens the **Rigs** tab too.
5. It takes about five seconds. When it is done, the message line under the
   top row says **Started** and the rig's name, the **RIG** plate shows the
   name with **Up** and how long, and the lamps turn green.
6. Turn the monitors up and play.

![The desk with no rig running: Start and Off on the RIG plate, only the Agent lamp lit, and the Rigs tab open over the rack: New rig, Save as… and Revert… in a row, Set up inputs and devices… under them, then the rigs, each with Start](img/start-a-rig.png)

**Unmeasured**, beside **Up**, is normal. Nothing in the rig listens to its
own sound yet, so the page tells you the rig is up but never claims it sounds
right.

## Stop the rig

1. Press **Stop**, at the left of the **RIG** plate.
2. The key turns red and reads **Sure?**, because stopping cuts the sound. The
   message line says what a second press does: "Press Stop again to stop
   electric_board: the sound stops".
3. Press **Stop** again within eight seconds. Leave it, and it lets go.

The message line says **Stopped**, and the plate shows the rig's name and
**Off**, with **Start** to bring the same rig back.

Stopping throws away any changes you have not saved. See
[Saving and going back](saving.md).

Closing the browser does not stop the rig, and neither does stopping the agent:
the rig keeps playing until you stop it.

## Use your phone as well

The agent normally answers only to the laptop it runs on. To reach it from a
phone:

1. If the agent is already running, press Ctrl+C in its terminal to stop it.
   The rig keeps playing. Then start it with this instead:

   ```bash
   sushi-rig agent --phone
   ```

2. It prints the address to open, one for each network the laptop is on
   (Wi-Fi, ethernet), such as `http://192.168.1.150:8029/`. The page on the
   laptop shows it too: open **Help** (press the load figures on the **LOAD**
   plate) and look under **Phone**.
3. On the phone, on the same network, open that address, starting `http://`.

If the agent you forgot to stop is still running, step 1 says so, and gives
the command that stops it.

A phone gets the same desk, its plates stacked one under another, with the
message line, **Undo** and **Mute** held at the top of the screen. Every
device shows the same rig, and a change on one appears on the others within
a second.

<img src="img/desk-phone.png" alt="The desk at a phone's width: the message line, Undo and Mute at the top, then the RIG plate with Stop, the rig's name and Save, the six STATUS lamps, LOAD and MASTER, MODE with Play lit, then SETLIST and the TUNER" width="320">

If the phone cannot open it, or you are playing away from home, read
[Playing out](playing-out.md): the phone's hotspot, a router that keeps Wi-Fi
devices apart, the firewall, and playing with the lid closed. The first phone
to reach the rig (2026-11-18) did so on the phone's own hotspot, after the
home router would not let it reach the laptop.

Started this way, anyone on the same network can open the page and change the
rig. There is no password. Use it on a network you trust.

## If something goes wrong

- **The page will not open, or the RIG plate reads "Not answering".** The
  agent is not running. Start it (step 2).
- **The message line starts "Not started".** The agent refused, and the line
  says why and what to do in a few words, such as **Interface not connected ·
  plug it in**. Hover over it, or press it to open **Messages**, for all of
  it.
- **The rig says it is up but you hear nothing, or only one side.** See
  [When something's wrong](troubleshooting.md).
- **You pulled an update and the page behaves oddly.** The agent keeps running
  the old code until it is restarted. See
  [When something's wrong](troubleshooting.md#after-an-update).
