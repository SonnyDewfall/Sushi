**Live mode has a switch on the desk (Sonny, 24 Dec).**

**Before:** the set-up screens kept a place for it, with nothing in it.
Live mode could only be read and set with `curl`. While it was on, RECORD
said **Can't record**, with the agent's reason, which told you to
`POST /live-mode`.

**Now:**
- **Live, at the top of the set-up screens, is the switch.** It reads
  **Off**, or lights and reads **On**. A press sends `POST /live-mode`, and
  the key's state is `/health`'s `agent.live`, read on load and on every
  poll. So a change made with `curl` or from another page shows by the
  next `/health` the page asks for. After a press, the key shows the
  answer until a poll begun after it reads the agent, so a second press
  made before that turns the first back instead of sending it again. It
  is disabled while a press waits for its answer.
- **While it is on, RECORD reads Live mode**, and its key is held with
  **Live mode is on: takes are off**.
- **The Record lamp is dark in live mode, not red** (Sonny's decision, 26
  Dec 2026). This narrows his rule of 2 Dec, "red whenever nothing can
  record", with one exception: live mode is chosen, not a fault, so red
  keeps meaning something is wrong. Its word is **live mode**, and its hover
  names the switch. Every other reason nothing can record is still red. So
  is live mode where the agent cannot keep it (its state file not read or
  written), which is a fault. Until this, the red lamp kept **Record: live
  mode** standing on the message line all night. Now nothing stands there
  for it.
- **A press is said on the message line, as Mute all's is.** It says **Live
  mode on**, or **Live mode off**, and names a take that was stopped to turn
  it on. Where that stop went wrong, it says so in red, in the recorder's
  words. Messages keeps the press's words. A refusal
  says **Not changed: live mode on**. No answer, a 504, or nothing within
  30 seconds says **Not confirmed: live mode on**, until a poll after it
  reads the agent. The 30 seconds is longer than the recorder's 20 seconds
  to stop a take, so a slow stop is still said in the agent's words. A
  press that also waits on the agent's record lock (a Keep being written)
  can pass it. It is then **Not confirmed**, and the switch reads off until
  the agent's wait ends, then on.
- **It is no Undo step and is live in Play** (`PLAY_RULE`'s `live_mode`),
  as Mute all is. One more press turns it back.
- **Mute all's key had the same fault on a second press,** and has the
  same fix: it shows its press's answer until a poll begun after it, and
  so does MASTER's **Muted**.

The agent is unchanged. Tested in Chromium against the agent over the fake
rig and recorder; not run on the rig, and with no take recording when it is
turned on.
*(2026-12-26)*
