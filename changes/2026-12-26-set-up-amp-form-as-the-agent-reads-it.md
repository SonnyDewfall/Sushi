**The set-up screen reads a rig's amp form as the agent's conversion does.**
*Before:* the options the screen's checks answer (`iosetup.rig_options`)
counted a rig-level `amp: {}` as one shared amp, and a channel's `amp: none`
as an amp of its own, though the agent's conversion between the forms
(`rigfile.amp_form_of`) and the compiler count neither. A rig with only a
channel set to no amp was offered "Its own amp" on every channel while the
Amps dropdown said "No amp"; one with `amp: {}` was offered the shared amp,
which names no model. *Now:* the options read the form through
`amp_form_of`, so both rigs are of no amp form. A test shows each. *(2026-12-26)*
