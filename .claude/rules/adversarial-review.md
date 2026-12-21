# adversarial review

every non-trivial change gets reviewed by somebody who did not write it, before it is
reported done. the author is the worst available reviewer of their own diff: they review
the code they *meant* to write, and the bug is always in the gap between that and the code
that is actually there.

this is a gate, not a courtesy. "i re-read it and it looks right" is not a review.

## every claim carries a proof and a test

a claim with no evidence is a note, and a note is not a finding. this binds both sides of the
review, and it is the rule the rest of this file is built on.

- **the author.** "it works", "the gate holds", "the limit is enforced", "nothing else reads
  this" - every one of those is a claim. each ships with the observation that produced it (the
  command, its output, the row count, the status code) **and** the test that keeps it true.
  reasoning about code you just wrote is a prediction; a prediction dressed as a result is the
  most expensive thing you can hand a reviewer
- **the reviewer.** a finding names the defect, the concrete input or state that triggers it,
  and what goes wrong as a result. "this could overflow" is a note. "at `n = 0` this divides
  by zero and returns NaN to the caller, which the caller stores" is a finding. a note may be
  raised as a question, never counted as a finding
- **the fix.** lands with a test that **fails before it and passes after**, in the same commit.
  mutation-check it: undo the fix, watch the test fail with the message you expect, restore. a
  test never seen red proves nothing, and this repo has shipped tests that passed against the
  very defect they were written for
- **a claim you cannot test** is either not true yet or not a claim. say which, and say what it
  would take to test it. "verified by reading" and "should work" are the phrases to catch
  yourself on

nothing is reported done on the strength of a note.

## when it is required

| situation | review |
|---|---|
| new feature, new endpoint, new module, new UI surface | required |
| security, auth, permissions, money, data deletion, migrations | required, and the reviewer is told which of those it touches |
| a fix to a bug that a test did not catch | required - the missing test is part of the finding |
| refactor that moves behaviour between files | required |
| typo, log line, comment, formatting, version bump | skip |

## the reviewer must be unbiased

unbiased means **structurally** unable to inherit the author's belief, not "asked to be
objective":

- a **different vendor**, not just a fresh context. the house judge is the codex reviewer
  (`/review`, or the `codex-reviewer` agent), which runs the strongest model the codex cli
  lists at `high` reasoning effort. a reviewer that watched the code being written already
  agrees with it, and one trained alongside the author shares its blind spots
- **a broken review blocks; a missing reviewer downgrades, loudly.** if codex is simply not
  installed here (`scripts/codex-review.sh` exits 3) a same-vendor claude reviewer stands in
  and says so in the first line of its report, because a reviewer sharing the author's blind
  spots is worth having only if the reader knows that is what they are reading. every other
  failure blocks: a bad ref, an empty scope or a crashed run is a broken review, not a
  missing one, and falling back would hide it. a change reported as reviewed on the strength
  of the author re-reading it is the failure this file exists to prevent
- give it **the diff and the requirement**. do NOT give it the plan, the reasoning, the
  commit body, or "here is why this is correct" - that is handing over the conclusion and
  asking for a rubber stamp
- ask it to **find what is wrong and propose the fix**, ranked by consequence. a review that
  comes back "looks good" without having tried to break something did not run
- it judges **quality**, not only correctness: is this the right shape, does it duplicate an
  invariant that already exists somewhere, will the next person to touch it understand it

## the six dimensions

a change is reviewed on all six. each is a distinct lens, and a reviewer handed one lens finds
what a reviewer handed "review this" does not:

| dimension | asks |
|---|---|
| security | what does this let somebody do that they must not - authorization on every new path, untrusted input reaching a sink, what the payload actually returns, secrets in logs or errors, and the door left open beside the one being closed |
| design | is this the right shape - does it belong where it was put, does it duplicate an invariant that already has a home, is the seam in the right place, will the next change here be cheap or expensive |
| usability | the person on the other end - can they find it, does it say what happened, is a refusal explained in terms of what to do next, is the failure state as designed as the happy one. for UI, `ui-integration.md` is the checklist |
| logic / flow | trace one real story end to end. state transitions, ordering, retries, partial failure, the second call, the concurrent call, the one that arrives out of order, and every state nobody designed for |
| best practice + standards | does it match this codebase's conventions and the language's, or did it invent a competing pattern beside an existing one. the rules in `.claude/rules/` are the standard, and the neighbouring code is the reference |
| sanity check | step back. does it actually do what was asked, is it obviously too much or too little code for the job, and would a colleague reading it cold understand why it exists |

on a large change, give each lens its own reviewer rather than several identical skeptics.
diversity of lens catches failure modes that redundancy cannot.

## the questions that find real defects

ask these across every dimension, in this order. they are the ones that have historically
found real defects here:

1. **is the control real?** treat a confident comment as a claim to test, especially one
   explaining why something is safe - the explanation is where the belief hides. grep for the
   READER on the write path: a value that is declared, validated, defaulted and published,
   with no consumer, enforces nothing
2. **is the gate watched rejecting something?** a test that never saw a violation refused is
   not a gate. mutation-check it: undo the fix, watch the test fail with the expected
   message, restore. tests have passed against the very defect they were written for
3. **which other path serves this same data, and at what bar?** one fixed door beside five
   open ones is not a fix
4. **what does the test not cover?** empty, huge, concurrent, malformed, timeout mid-write,
   negative, unicode, null, permission-denied
5. **does this duplicate a rule that already lives somewhere?** one invariant written twice
   is the most expensive shape in a codebase - it drifts, and the copy nobody remembers is
   the one that is wrong
6. **is it the right altitude?** would a smaller change have done it, and does this introduce
   a competing pattern beside an existing one
7. **does it reach every surface its concept already has?** a capability delivered on the one
   screen it was asked for, while the same object is displayed in four other places, is a
   feature nobody will find. `feature-reach.md` is the inventory to run

## running the review

- **the reviewer must not fan out.** a review agent that spawns its own sub-agents dies at
  synthesis and returns nothing usable. one reviewer, one context, its own tool calls
- **a review arrives all at once.** measured here: a 6m25s codex review emitted a single
  message at line 2957 of a 2969-line transcript. there is no partial delivery to collect, so
  budget for the whole run rather than planning to read findings as they land. an interrupted
  review has produced nothing, and its progress log is the only record of how far it got
- **more than one lens beats more reviewers of the same kind.** where a change can fail in
  several ways, split the six dimensions above across reviewers rather than running three
  identical skeptics

## acting on findings

- **verify before you pay.** check the consequence against the running code. a finding can
  state a real gap with an inflated consequence, and the right action there is to record it,
  not to change a schema or a config contract on a guess
- a finding you disagree with gets an argued answer, not silence. if it was wrong, the reason
  it looked right is usually worth a comment in the code
- a real finding that the suite could not have caught means **the gate was missing**, so the
  fix ships with the test that would have caught it
- findings that are real but out of scope go to the tracker with an owner, never to "we will
  fix it later"

## reporting

when the change is reported done, say who reviewed it, **which of the six dimensions were
covered**, what each found, and what was fixed versus recorded. every claim that survives into
that report carries its proof and the test pinning it, per the rule at the top of this file.

a "reviewed, no findings" line with no named dimensions and no evidence of an attempt to break
something reads as a review that did not happen, because that is usually what it is.
