**The set-up screens on the desk (#408).**
*Before:* the set-up back end answered, but nothing on the desk used it:
naming a socket or moving a channel to another input meant editing a file.
*Now:* the Rigs tab's **Set up inputs and devices…** opens two screens over
the desk's body. **Inputs, tracks and outputs** shows the rig picked as
Sushi's 8 inputs, its tracks and 8 outputs, with how many of each it takes;
a channel's input, amp (the shared amp, greyed with the reason off its
role, its own, or No amp, `amp: none`), model and recording group, the
shared amp's input and model, the master's output and new groups are all
dropdowns. **This machine's devices** names a socket by picking what it is,
pairs it, labels it and sets a controller's port. Each change is checked
by the agent as it is made, and its refusals are shown in the compiler's
words; Save writes the machine file and then the rig, through the rig
files' own write (`GET`/`POST /rigs/{name}/layout`, new), and is held in
Play. With the rig up, the line says what a save will do, live or a
restart. The devices are read on open and on Refresh, never polled. Live
mode's switch has a place and is not built. Tested in Chromium against a
real agent over a temporary checkout and the rig's pw-dump capture; not
tried on the rig, nor in the glass skin, which is not in this branch. *(2026-12-24)*
