**A rig save is checked for amp knobs by what it would write, not by what
it sends.** *Before:* a layout save was checked against `amps_hash` only
when its body gave an amp's `parameters`. An amp can have no knobs until a
rig Save writes them: the Amps conversion from no amp writes its plugin
and model, no knobs. (Add amp writes the default knobs.) So a conversion from such an amp
sent none and was not checked. Shared to per channel, it removed the shared amp along with
knobs saved meanwhile, and said "Saved". Back to one shared amp, keeping a
channel's, it dropped that channel's new knobs. *Now:* every
`POST /rigs/{name}/layout` sends `amps_hash` (a 400 without). Under the rig
files' lock, the agent compares every amp's plugin and knobs before and
after the write. Where they would change (a conversion either way, Remove
amp, a new model), a file whose amps changed since the read is refused,
409 `stale`, nothing written. Where they would not (a plain save), the
hash is not checked, and knobs saved elsewhere are kept as before. The
reference says so. Tests: both knob-less conversions, Remove amp and a
model change refused after a knob change, the same saves going through
when nothing changed, a plain save after a knob change, and the 400, in
the agent and, for shared to per channel, in Chromium. *(2026-12-26)*
