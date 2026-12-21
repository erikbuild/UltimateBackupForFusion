---
description: adversarial review of the current change by the codex reviewer, across the six dimensions.
---

dispatch the `codex-reviewer` agent. it runs `scripts/codex-review.sh`, which reviews with
the strongest model the codex cli lists, at `high` reasoning effort, against the standard in
`.claude/rules/adversarial-review.md`.

pick the target from `$ARGUMENTS`, defaulting to the working tree:

| arguments | target |
|---|---|
| none | `--uncommitted` |
| `--base <ref>` | everything since that ref |
| `--commit <sha>` | one commit |
| anything else | pass through as focus text for the reviewer |

then:

1. report the findings verbatim, ranked as codex ranked them
2. name which of the six dimensions were covered
3. for each finding, decide out loud: fix now, record in the tracker with an owner, or
   argue back with a reason. silence on a finding is not one of the three
4. a real finding the suite could not have caught means the gate was missing. the fix ships
   with the test that would have caught it, failing before and passing after

do not fix anything while the review is still running. read all the findings first, then
decide - a fix applied mid-review invalidates the rest of the diff being reviewed.

if the wrapper exits 3, codex is not set up on this machine: the agent falls back to a
same-vendor claude review and opens with a banner saying so. reproduce that banner at the
top of what you report - it is the reader's only signal that the reviewer shares the
author's blind spots. tell them `npm i -g @openai/codex && codex login` gets the real one.

on any other non-zero exit, report why and stop. do not review the change yourself
instead.
