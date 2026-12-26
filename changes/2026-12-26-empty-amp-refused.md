**An empty or blank `amp:` is refused.** A rig with no amp leaves `amp:`
out (Sonny, 26 Dec; ADR-0003). A rig-level `amp: {}` or a blank `amp:`,
which compiled as a rig with no amp, is now refused as an `amp:` naming no
model is, with the error saying to name a model or leave `amp:` out, and
that Add amp gives it one. A channel's empty or blank `amp:` is refused the
same way, saying to name a model or write `amp: none`. No shipped rig or
example has either. *(2026-12-26)*
