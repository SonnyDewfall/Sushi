**Set up reads an empty or blank `amp:` as the shared amp, refused.**
*Before:* the set-up screen read the Amps form as a rig-level `amp:` with
something in it, so `amp: {}` and a blank `amp:` showed as a rig of no amp,
while the agent and the compiler read them as the shared amp's and refuse
them. *Now:* the screen reads them as the shared amp too, and says the
compiler's refusal ("the shared amp: amp: is empty …") on its line. The
shared amp's model dropdown says "No model: choose one", and choosing a
model mends the rig. A blank `amp:` used to stop the screen drawing (it
read the model of nothing); it no longer does. `amp: [1]` and other
non-mappings are still no amp form, as in the agent. Tested in Chromium
for both, and the reader's values against the agent's. *(2026-12-26)*
