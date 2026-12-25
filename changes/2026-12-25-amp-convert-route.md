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

Tested against frozen rigs (electric-clean's shared amp with knobs, and
two-amps), with the real conversions; nothing here runs against a live
Sushi or NAM, and none of it changes what a running rig plays. *(2026-12-25)*
