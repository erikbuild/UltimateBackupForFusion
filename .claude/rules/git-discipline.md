# git discipline

## commit prefixes

| prefix | when |
|---|---|
| `checkpoint:` | before starting work or anything risky. rollback target |
| `feat:` | new functionality |
| `fix:` | bug fix |
| `refactor:` | restructure, no behaviour change |
| `wip:` | pausing mid-work |
| `docs:` | documentation only |
| `style:` | formatting / css, no logic |
| `perf:` | performance |
| `test:` | tests only |
| `infra:` | docker, ci, config |
| `schema:` | db migration / schema |
| `chore:` | deps, lockfile, generated files |

format: `prefix: lowercase imperative, no period`. optional scope: `feat(api): add rate limit headers`.

## the prefix is not the message

the prefix is a tag for tooling (grep, changelog gen, reverts). it does not excuse a lazy subject or a missing body.

- **subject** (first line) states *what changed* in one imperative sentence. under 72 chars. no period
- **body** (after a blank line) explains *why* - the constraint that forced the change, the alternative rejected, the bug number, the incident, the benchmark that prompted the perf work. the diff already shows *what*; the body supplies the *why* the diff cannot
- **when a body is required**: any schema change, any infra change, any non-obvious fix, any behaviour change a teammate would want context for. trivial typo / rename / formatting commits can skip the body
- **when a body adds nothing**: don't write one. "fix: typo in readme" is complete on its own

bad:
```
fix: null check
```

good:
```
fix: null check in upload handler when payload is empty

users hitting /v1/upload with a zero-byte body were getting a 500 instead of
a 400. reproduced from the bulk-import feature on staging (incident INC-412).
the handler assumed req.body always had a `file` field; now returns a
validated error response upstream of the multipart parser.
```

if the body would just restate the subject, rewrite the subject.

## changelog entry rides with the code

every bump-worthy commit (`feat`, `fix`, `perf`, `schema`, `infra`) must include both:

1. a `Changelog:` trailer in the commit message (enforced by `commit-msg` hook)
2. a prose entry in `docs/CHANGELOG.md` staged in the same commit

the prose entry is one bullet under `## YYYY-MM-DD` → `### <category>`. the audience is a human reading release notes. see the `changelog-discipline` skill for the full format and agent workflow.

skipping the prose entry leaves a notable commit with no release note. the trailer is only the marker; the prose entry is the note.

## before starting any non-trivial change

```bash
git add . && git commit --allow-empty -m "checkpoint: before <what>"
```

why: gives you a clean rollback target if the change goes sideways.

## commit often - do not batch

the #1 failure mode for an agent is editing 15 files across an hour of work and then asking the user "should i commit?" that is worse than making 5 real commits as you go:

- if something fails mid-task, there's no rollback target between the start and where you are now
- the reviewer gets a single tangled diff instead of a readable sequence
- the commit body has to paper over the fact that multiple unrelated things happened in one commit

**you should commit every time you finish a logical unit.** a logical unit is *"one idea you could describe in a subject line"*. not "everything for this feature" - that's a pull request, not a commit.

triggers - commit when any of these are true:

- you finished a thing that works on its own (added a rule file, wrote a function, fixed one bug, renamed one module)
- you've touched more than ~3 files since the last commit
- you're about to start something risky (that's a `checkpoint:` commit - empty is fine)
- you're about to run tests / `make preflight` for the first time on a chunk of changes
- a user message interrupts the current task (commit the progress before switching context)

don't count lines; count ideas. a 200-line refactor of one file is one commit. a 4-line change across 5 files is usually 2-3 commits.

the **before pushing** section below is how you clean up a noisy commit stream into something worth reviewing. a noisy stream locally is fine and expected. a noisy stream in the pushed history is not. the separation matters: you optimise for rollback during the work, then optimise for readability before the push.

```bash
git commit -m "feat: add rate-limit headers to public api"
git commit -m "fix: null check in upload handler when payload is empty"
git commit -m "schema: add updated_at column to users"
```

## before pushing

run these in order. do not skip.

1. `git log --oneline @{upstream}..HEAD` - list every commit you're about to push. read each subject line
2. squash the noise. if the list contains `checkpoint:`, `wip:`, or `fix:` commits that exist only because the previous commit was wrong, **interactive rebase before pushing**:

   ```bash
   git rebase -i @{upstream}
   ```

   in the editor: keep one `pick` per logical change. mark every checkpoint, wip, or fix-the-previous-commit as `fixup` (or `squash` if you want to merge the message). result: pushed history reads as a clean sequence of meaningful commits, not a debugging tape

   what to squash:
   - `checkpoint: before X` followed by `feat: X` -> drop the checkpoint, keep the feat
   - `feat: X` followed by `fix: typo in X` -> fixup the typo into the feat
   - 5 wip commits + 1 final -> squash all 6 into one commit with the final message

   what NOT to squash:
   - two genuinely separate features
   - schema change + the code that uses it (these belong as separate commits so a revert can target one)

3. `git diff @{upstream}..HEAD` - read every line of the **net** diff you're pushing. remove debug prints, dead comments, temporary workarounds. if you spot one, amend the commit it came from (interactive rebase, edit, fix, continue)
4. `make preflight` - secret scan + commit-readiness
5. confirm everything in the push belongs together. unrelated cleanup goes on a different branch
6. each commit message describes the final state of that commit, not the journey. `add k6 load test suite`, not `add k6, fix bc, fix counts, re-run`

## hard rules

- never amend a pushed commit. why: anyone who pulled the old sha now has a fork
- never force-push `main` or any shared branch
- never use `--no-verify`. if a hook complains, fix the cause
- one commit per logical unit, not one per file
- code comments describe what the code does now, never what it used to do (`// fixed: was broken`, `// changed from X` - both forbidden)

## attribution

no `Co-Authored-By` lines.
