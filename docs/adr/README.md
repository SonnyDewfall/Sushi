# Architecture decision records

An **architecture decision record** (ADR) is a short file that records one
decision about how the rig is built: what was decided, why, and what follows
from it. Decisions made before 24 Dec 2026 are recorded in
[MANIFEST.md](../../MANIFEST.md) and the [design pages](../design/README.md).
New ones go here, starting with [ADR-0001](0001-record-architecture-decisions.md).

## When to write one

Write one when a choice:

- is hard to undo;
- shapes more than one module; or
- was argued between options.

Examples are a new process in the rig, a change to the rig file's shape, or
a reason to patch Sushi. A bug fix or a new plugin doesn't need one.

## How they work

- **One decision per file**, named `NNNN-short-title.md`. Numbers are four
  digits, never reused, and taken in order.
- **Statuses:**
  - **Proposed**: written up, open for discussion.
  - **Accepted**: Sonny has decided. Only Sonny accepts or rejects one.
  - **Rejected**: decided against. It stays, so the reasoning isn't lost.
  - **Superseded by NNNN**: replaced by a later ADR, which links back.
- **An accepted ADR isn't edited** except to change its status. A changed
  decision is a new ADR that supersedes the old one.
- **Diagrams** are Mermaid in ```mermaid blocks, rendered before they are
  pushed ([Design: diagrams](../design/README.md#diagrams)).
- Each ADR is added to the index below, and gets a dated entry in the MANIFEST.

## The template

```markdown
# ADR-NNNN: <the decision, in a few words>

- **Status:** Proposed | Accepted | Rejected | Superseded by NNNN
- **Date:** YYYY-MM-DD
- **Decided by:** Sonny (blank while Proposed)
- **Issue:** #NNN

## Context

What is true now, and what forces a decision. Facts, each with where it is
from.

## Options considered

Each option and what it costs. This section is optional when there was only
one.

## Decision

What was decided, in the active voice: "The rig will …". While Proposed:
what is proposed, and what is left for Sonny.

## Consequences

What becomes easier, what becomes harder, and what has to be done.
```

## Index

| ADR | Title | Status | Date |
|---|---|---|---|
| [0001](0001-record-architecture-decisions.md) | Record architecture decisions | Accepted | 2026-12-24 |
| [0002](0002-many-channels.md) | Many channels, and adding one without a restart | Accepted | 2026-12-24 |
| [0003](0003-amp-per-channel.md) | An amp per channel, each in a Carla of its own | Accepted | 2026-12-24 |
