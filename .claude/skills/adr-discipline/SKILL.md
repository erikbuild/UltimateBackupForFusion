---
name: adr-discipline
description: Recording an architecture decision as a numbered ADR under `docs/decisions/`. Use when the team lands a non-reversible or hard-to-reverse technical decision - choosing a library/framework/datastore, designing a schema or public API, an auth/session model, a protocol, a build/deploy topology, or a non-obvious workaround that a future reader would otherwise undo. Also use when asked to "write an ADR", "record this decision", or when a decision in chat needs to become durable. Covers when a decision is ADR-worthy vs a one-line AGENTS.md memory, the numbered-file naming, the status lifecycle, the required sections, and superseding rather than editing.
---

# adr discipline

architecture decision records are the durable, reviewable memory of *why* the
system is shaped the way it is. they live in `docs/decisions/` as numbered,
append-only markdown files. an ADR is not a design doc and not a ticket - it
captures one decision, the forces behind it, and what it commits the team to.

## when to write one

write an ADR when a decision is **hard to reverse** and a future reader would
otherwise ask "why on earth was it done this way" and quietly undo it:

| write an ADR | don't - use a one-line AGENTS.md memory instead |
|---|---|
| picking a datastore, ORM, http framework, queue | pinning a patch version of a dep |
| an auth / session / authz model | adding a log line or a metric |
| a public API shape or wire protocol | a naming convention for one module |
| event-sourcing vs crud, sync vs async boundaries | a typo / formatting fix |
| a non-obvious workaround with real blast radius | anything the diff already explains |

the split with `engineering-standards.md` "capture decisions worth
remembering": that rule is for the lightweight one-dated-line memory in
AGENTS.md. an ADR is the heavier record - reach for it when the decision has
consequences a single line can't carry, or when it was contested and the
rejected alternatives matter.

if unsure: did we weigh alternatives and pick one with trade-offs? → ADR.
did we just do the obvious thing? → memory line or nothing.

## how to write one

1. find the next number: `ls docs/decisions/` - take the highest `NNN-` and add one, zero-padded to 3 digits (`008`, not `8`)
2. copy `docs/decisions/0000-template.md` to `docs/decisions/NNN-short-kebab-title.md`
3. fill every section (see below). delete nothing - an empty section means you haven't finished thinking
4. commit with the code it justifies, prefix `docs:`, and add a `Changelog:` trailer if the bundle enforces one

## required sections

mirror the template exactly:

- **title** - `# ADR-NNN: <lowercase imperative or noun phrase>`
- **status** - one of `proposed`, `accepted`, `superseded by ADR-NNN`, `deprecated`. new decisions land as `accepted` once merged; use `proposed` only while the MR is open
- **date** - `YYYY-MM-DD`, the day it was decided
- **deciders** - who owns this call (team or names)
- **context** - the forces: requirements, constraints, what made this a real choice and not a default. no solution here
- **decisions** - what was decided. if several sub-decisions belong to one theme, use `###` sub-headings (see an existing multi-part ADR). state the chosen option *and name the rejected ones with the one reason each lost*
- **consequences** - what this commits the team to: what gets easier, what gets harder, what new failure modes or follow-up work it creates. positive and negative both

## superseding - never rewrite history

an accepted ADR is immutable. when a later decision overturns it:

1. write a **new** ADR that references the old one in its context
2. edit only the **status** line of the old ADR: `status: superseded by ADR-NNN`
3. do not delete or rewrite the old ADR's body - the reasoning was true at the time and explains the path

the one exception: fixing a typo or a broken link in an existing ADR is fine.
changing what it decided is not - that's a new ADR.

## writing style

follows `writing-style.md`: lowercase headings, tables over paragraphs, say
what things are. an ADR a stranger can't follow in two minutes is too long or
too vague - tighten the context, don't pad the decision.
