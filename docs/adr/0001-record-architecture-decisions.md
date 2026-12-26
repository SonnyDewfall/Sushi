# ADR-0001: Record architecture decisions

- **Status:** Accepted
- **Date:** 2026-12-24
- **Decided by:** Sonny
- **Issue:** #400

## Context

The rig's decisions are spread across several places:

- [MANIFEST.md](../../MANIFEST.md), a dated narrative now over 12,000 lines;
- the [design pages](../design/README.md);
- issue threads;
- module docstrings.

Each place records why something was built, but none says, at a glance,
what was decided, when, by whom, and whether it still stands. A decision
that was later reversed reads the same as one that holds.

Bigger decisions are coming with guitar MIDI (#283): how many channels a
rig can have, whether Sushi is rebuilt, and how recording works. Sonny wants
these discussed and decided on purpose, and kept where they can be found.

## Decision

The rig will record its architecture decisions as ADRs in `docs/adr/`. They
follow Michael Nygard's form ("Documenting Architecture Decisions", 2011):
Context, Decision and Consequences, plus the options considered. The rules
are in the [ADR README](README.md):

- one decision per numbered file;
- statuses Proposed, Accepted, Rejected and Superseded;
- only Sonny accepts or rejects one;
- an accepted ADR is changed only by a later one that supersedes it.

Diagrams in ADRs and design pages are Mermaid in the Markdown, checked by
rendering them before they are pushed.

## Consequences

- A decision has one place, with a status that says whether it still holds.
- A Proposed ADR is how a decision is put to Sonny. Work that depends on it
  waits for *Accepted*, as #400's build waits for ADR-0002.
- Earlier decisions stay where they are, in the MANIFEST and the design
  pages, and are not copied here. A new ADR may link to them.
- The MANIFEST still gets a dated entry for each ADR, so the narrative stays
  whole.
- There is one more thing to keep up. It is meant for decisions that are
  hard to reverse, not for every change.
