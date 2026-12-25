**The set-up screen's amp conversion is the rig file's own (#128)**

`POST /rigs/{name}/amps {"form": "none" | "shared" | "per_channel"}` answers
the rig, or the draft the screen sends, in that amp form, converted by
`rigfile.with_amp_form`, which is `rigfile.amp_per_channel` and
`rigfile.shared_amp` with "none" beside them. It writes nothing. The set-up
screen had converted on its own, and a compare of the two on the fixtures
and the committed rigs found it different in two ways that matter: to an
amp per channel it kept the model and dropped the plugin and every knob (a
shared amp at Output Lvl 4.0 became channel amps at the default 0, a level
change on conversion); and it made two amps on two inputs one shared amp
without a word, the second input's channel playing dry after, where
`shared_amp` refuses, as Sonny decided on 24 Dec. The route refuses as
`shared_amp` does, `409 amp_form` with the problems, for the screen to show
on its Amps line. From no amp to shared it takes the model the screen gives.

The compiler now checks the shared amp's plugin, model and knobs as it
checks a channel's own amp (`amp.amp_problems`): a knob that is not a
number (`"loud"`, `true`), not one of NAM's (`Bogus`) or out of its range
(`1e9`) was compiled before, and refused only later, if at all, by the
fixtures' own check of the compiled config. No committed rig or frozen
fixture fails the check (all 33 rig files, on master and here). The
conversion refuses an amp that is not one (a channel's `amp:` a list was a
500) before it converts, and "none" also takes away `amp: none` on a rig
that has no amp otherwise.

Tested against frozen rigs (electric-clean's shared amp with knobs, and
two-amps), with the real conversions; nothing here runs against a live
Sushi or NAM, and none of it changes what a running rig plays. *(2026-12-25)*
