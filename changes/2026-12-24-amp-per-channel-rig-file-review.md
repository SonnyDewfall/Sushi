**An amp per channel (#128), part 2: the review's fixes.**
- A shared amp's `input:` that no channel plays from is refused at
  compile; it had put the amp in front of input 1 in silence.
- At the start, a shared amp off the guitar's role is wired only from a
  role of exactly one port. Otherwise it is left unwired, and the start
  says `THE AMP IS NOT WIRED` with the reason. The guitar's own fallback to
  Sushi's first input is kept. Where the machine file gives guitar-in
  other than one port, the start's warnings now say so
  (`THE AMP IS WIRED BY POSITION`), not stderr alone.
- Converting to an amp per channel refuses a shared amp whose knobs a
  channel's `amp:` may not have, rather than writing a file the compiler
  refuses.
- A channel `amp:` must be on a mono channel.
- Converting to one shared amp refuses channels with different models
  unless the caller names the one to keep. It writes `input: guitar-in`
  when the caller says the file stated it.
- `selftest`'s probes, a load's note on the amp, the page's amp card and
  the desk's Add amp all follow the shared amp's role and `amp: none`
  instead of `guitar-in`. GET /amp now gives `role` and `dry`.
- Add amp counts a channel's own amp, and `doctor` lists channel-amp
  models.
- A guard over the frozen rigs checks that none compiles `_amps` or
  `_amp_dry`, and that each `_amp` is the file's `amp:` exactly.

*(2026-12-24)*
