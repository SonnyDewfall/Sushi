**The set-up screen converts amp forms through the agent, and saves the knobs (#408, #128)**

The Amps dropdown on the Inputs, tracks and outputs screen no longer
converts between no amp, one shared amp and an amp per channel itself: it
sends the draft to `POST /rigs/{name}/amps`, which converts it as
`rigfile.amp_per_channel` and `rigfile.shared_amp` do, and shows the answer
on the Amps line, the notes when it converts and the refusal when it will
not. Switching to an amp per channel now gives each channel behind the
shared amp its plugin and every knob, where the page had written the model
alone (a shared amp at Output Lvl 4.0 became channel amps at the default
0); and two amps on two inputs are refused one shared amp, as Sonny
decided on 24 Dec, where the page had made the second input's channel dry
without a word. A refused switch leaves the draft as it was.

The layout save (`POST /rigs/{name}/layout`) carried an amp's model only,
so the knobs a conversion gave were lost at Save: it now takes an amp's
`plugin` and `parameters` too and writes them as given; an amp given no
knobs is kept as before (the file's knobs while its model stays).

After review the screen sends an amp's plugin and knobs only for an amp
that is not the file's at the same place, which is one a conversion made.
It had sent them for every amp as the screen read them, so a save put back
knobs that had been saved since the screen opened (Input Lvl 5.0 back to
1.5). An amp sent with `parameters: {}` keeps the file's knobs and plugin,
where it had dropped them all. The save refuses an amp whose knob is not a
number, not one of NAM's or out of its range, in the compiler's own words.
The Amps dropdown's answer is dropped if another conversion or an edit
came after it was asked, as a late check is, and the Amps line goes with
the next edit.

Shown in Chromium against the real agent and its fake rig, both ways, and
the conversions against frozen rigs. Not tried on the rig, or with a live
NAM: none of it changes what plays until the rig is reloaded, and a rig
with channel amps still does not start (#128). *(2026-12-25)*
