# architecture decisions

this directory holds architecture decision records (ADRs): the durable,
append-only log of *why* the system is shaped the way it is. one file per
decision, numbered in order.

## how it works

- new decision → copy `0000-template.md` to `NNNN-short-title.md`, next number, zero-padded
- a merged ADR is immutable. to overturn one, write a new ADR and set the old one's status to `superseded by ADR-NNNN` — never rewrite its body
- what counts as ADR-worthy (vs a one-line note in AGENTS.md memory) is covered by the `adr-discipline` skill

## status values

| status | means |
|---|---|
| `proposed` | under discussion, MR open |
| `accepted` | decided and in effect |
| `superseded by ADR-NNNN` | replaced by a later decision |
| `deprecated` | no longer relevant, not replaced |

## index

| ADR | title | status |
|---|---|---|
| 0000 | template (not a real decision) | — |
