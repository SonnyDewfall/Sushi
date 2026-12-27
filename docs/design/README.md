# Design

Why the rig is built the way it is. None of this is needed to play it (the
[user guides](../guide/README.md) are for that) or to look something up (the
[reference](../reference/README.md)).

| Page | What it answers |
|---|---|
| [The problem, and the architectural decision](problem-and-decision.md) | Why Sushi's config is hard to author, and why Sushi is both where a sound is built and where it runs |
| [Quality principles](principles.md) | What "good" means here: the nine principles a change is argued against, and where they disagree |
| [Where this is going: v2](v2.md) | The direction: a live-first rig that writes its own readable files |
| [What this project owns](ownership.md) | What other Sushi tools do, and why this one keeps a file as the source of truth |
| [Setting up inputs, amps and recording](io-setup.md) | #408's design: the desk's screens for this machine's devices and a rig's inputs, tracks and outputs, what each writes, and the API they need. A mock-up, not yet built |
| [A MIDI rig](midi-rig.md) | The guitar as a MIDI instrument through a Fishman TriplePlay Express: what is known, what is not, and the plan |
| [Many channels, easily](channels.md) | Why a rig has at most three channels and a restart to add one, what Sushi 1.3.0 allows, and the options for Sonny (#400, ADR-0002) |
| [Pickup day](pickup-day.md) | The prompt Sonny pastes into Claude Code on the laptop the day the pickup arrives: #284's checks, the machine file, what is still open about synth channels, and a first listen to the shortlisted synths |
| [Pedal check](pedal-check.md) | The prompt for a laptop session with Sonny and the FBV that hears what MIDI's "Not yet verified on the rig" lists for the pedals: the agent's link, the heel, a mute, live assignments, a blend, a replug and the restarts |
| [The implementation brief](IMPLEMENTATION_BRIEF.md) | The brief the project started from |
| [synth-lead exited on `up`](synth-lead-exit.md) | Sonny's post-mortem of 19 Nov 2026: why `plugins add` searches the multiarch LV2 folder and `up` checks `plugins/` before starting Sushi (#188, since fixed) |

## Decisions: the ADRs

From 24 Dec 2026, decisions about how the rig is built are recorded one by
one as architecture decision records in [docs/adr](../adr/README.md):
what was decided, why, and whether it still stands. Earlier decisions stay
in these pages and the MANIFEST.

## Diagrams

Diagrams are kept as code. They are Mermaid, in ```mermaid blocks in the
Markdown itself, so they change in the same commit as the text and GitHub
draws them where the page is read. Don't commit an image of a diagram.

- **Render each one before pushing it.** GitHub shows a block that doesn't
  parse as an error box, without a word to anyone.
  `tool/spikes/channels/render_mermaid.py` renders every block of a page with
  mermaid-cli and fails on one that doesn't parse
  ([how](../../tool/spikes/channels/README.md)).
- **Look at the result as well.** Mermaid's own C4 diagrams (`C4Context`,
  `C4Container`, `C4Component`) are marked experimental, and in
  [channels.md](channels.md) they parsed but put labels over boxes. The C4
  views there are flowcharts in C4's style: `[Person]`, `[Container: …]` and
  `[Component: …]` in the boxes, with C4's colours.

## About the brief

`IMPLEMENTATION_BRIEF.md` is kept as history, not as a spec: **where it and the
code disagree, the code is right.** Two known cases: the `initial_state` shape
it describes does not load in Sushi 1.3.0 (see the docstring of `emit.py`), and
its sketch of elkpy's API is wrong in places (see the docstring of `live.py`).
Its §2 lists domain facts that are easy to get wrong; several contradict a
reasonable first guess. The file paths inside it are as they were when it was
written. The single-file prototype it refers to was deleted on 2026-10-31; git
history has it.

What was done, found and decided since, in date order, is in
[MANIFEST.md](../../MANIFEST.md) up to 2026-12-24, and after that in
[changes/](../../changes/README.md), a file per change.
