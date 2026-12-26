**The set-up screen reads a blank channel `amp:` and a rig-level list as
the agent does.** *Before:* the page's reading of a rig's amp form
(`setupAmpForm`) counted a channel as having its own amp only when its
`amp:` was a mapping. The agent's `amp_form_of` counts any `amp:` but
"none", a blank one too, so the API offered "own" while the screen said
no amp form. And a non-empty rig-level list (`amp: [1]`) counted as the
shared amp on the page and as no amp form in the agent. *Now:* both read
as `amp_form_of` reads them. A rig.js test shows each. *(2026-12-26)*
