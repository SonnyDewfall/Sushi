**On the set-up screen, an empty `amp: {}` is no shared amp.** *Before:*
the page's own reading of a rig's form (`setupAmpForm` in rig.js) took any
rig-level `amp:` mapping, an empty one too, as the shared amp, and drew its
input and a model dropdown with no model in it. The compiler starts no amp
for it and the agent's conversion counts it as no amp. *Now:* only an `amp:`
with something in it is the shared amp, as `rigfile.amp_form_of` has it. A
test shows the empty one read as no amp form and its channel as dry. *(2026-12-26)*
