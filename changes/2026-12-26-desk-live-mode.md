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
  next `/health` the page asks for.
- **While it is on, RECORD reads Live mode**, and its key is held with
  **Live mode is on: takes are off**. The Record lamp stays red, as it is
  whenever nothing can be recorded (the decision of 2 Dec). It now says
  **live mode** instead of **can't record**, and its hover names the switch.
- **A press is said on the message line, as Mute all's is.** It says **Live
  mode on**, or **Live mode off**, and names a take that was stopped to turn
  it on. While live mode holds, the line shows the Record lamp's **Record:
  live mode** over that, and the press's words are in Messages. A refusal
  says **Not changed: live mode on**. No answer, a 504, a 502 `not_held`,
  or nothing within 30 seconds says **Not confirmed: live mode on**, until
  a poll after it reads the agent. The 30 seconds is longer
  than the recorder's 20 seconds to stop a take, so a slow stop is still
  said in the agent's words.
- **It is no Undo step and is not held by Play,** as Mute all is not. One
  more press turns it back.

The agent is unchanged. Tested in Chromium against the agent over the fake
rig and recorder; not run on the rig, and with no take recording when it is
turned on.
*(2026-12-26)*
