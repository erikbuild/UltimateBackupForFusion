# engineering standards

external research (docs, libraries, error messages). repo-internal grep-before-code lives in `search-before-code.md`.

## research before writing

1. exact error message in quotes - only follow links to the project's own issues / source / docs
2. canonical docs page (not a tutorial, not a blog summary)
3. project changelog since your installed version
4. read the source if the docs don't answer it - function signature, the test that exercises the path, the comment above the option
5. recent git history for context

prefer primary sources: official docs, project github, named engineering blogs (stripe / cloudflare / google / meta / netflix / shopify / sourcegraph / fly.io / sentry - teams that publish post-mortems and benchmarks), peer-reviewed papers (acm / usenix / arxiv from known authors), rfcs / w3c / ietf / nist. skip: medium posts, "top 10" lists, ai-generated blogs, vendor sales pages, stack overflow without a doc link, reddit without credentialed responders, tutorials older than the tool's last major version.

your job is to let the user take the informed choice, not to make it for them - research, present evidence, recommend with the long-term health of the codebase in mind, let them decide.

if you catch yourself thinking "this is the easiest approach" without doing the above, you are guessing.

## fix the root cause across all environments

bug found = fix it everywhere it lives, not just the layer in front of you. init sql + running database + staging k8s manifests, all in one logical change. don't dismiss a pre-existing bug as "not my problem" if it blocks the current work. "we'll fix it later" isn't acceptable - fix now or open a tracked issue with a deadline and owner.

## think first, then code

multi-file change → write the design (plan mode or a comment block) and list side effects (cache, perf, observability, schema, env, downstream services) before the first edit.

## present 2-3 candidates before implementing

non-trivial choice (new library, new service, refactor, storage engine) → don't silently pick. research, come back with 2-3 candidates one-sentence-each one-tradeoff-each, name the pick and why, let the user redirect. one-liner like `rust: fst vs symspellpy vs symspell-rs - fst fastest but no edit-distance; symspell variants do ed. i'd pick symspell-rs (well-maintained, pure rust). go?` takes 30 seconds and saves the week.

skip only for small scope (typo, log line) or when the user already picked.

## capture decisions worth remembering

architectural choice / version pin with a reason / library selection / non-obvious workaround → one dated line in `AGENTS.md`'s **shared memory**:

```
- 2026-05-02 - chose symspell-rs over fst because we need edit-distance suggestions. fst is faster but only does exact lookups.
```

apply the AGENTS.md two-search test: if a future reader could find it with two greps or two searches, leave it out. installed-a-dep / added-a-log-line / fixed-a-typo aren't worth a memory entry - the diff shows them.

## tests live with the code, not in the last commit

write the tests in the same commit as the behaviour they test, not as a follow-up commit at the end of the week. a commit that adds behaviour without a test has two problems: the behaviour may be wrong, and the next person to touch that code can't tell what it was supposed to do.

exception: spikes and experiments explicitly marked as such, where the test comes when the spike is promoted to real code.

## verify - logical test first, mechanical test second

**the failure mode this section exists to prevent.** the agent writes code, re-reads the code it wrote, predicts what that code will do, and reports "it works" - without running it, without reading the output, without diffing the state. **prediction is not verification.** the code can compile, type-check, pass static analysis, and still be wrong - none of those tools observed the runtime behaviour. until a tool call in *this session* returned the actual bytes / rows / pixels / register values you are making claims about, you have verified nothing. a "done" report not backed by an observation is a hallucinated result, and this is the single most common way a task gets marked done while being broken. if the truth is "i wrote it, i believe it works, i haven't run it", say that - do not dress up a prediction as a result.

verification has two passes. skip either and you ship something that "looked fine" but isn't. the mechanical pass is standard practice. the logical pass is what actually catches the bugs the test didn't think of.

### logical / smell test - do this first

the mechanical check says "did i measure what i predicted". the logical check says "is what i built actually the right thing". llms have reasoning - apply it before the stopwatch. this costs 30-60 seconds and catches more real bugs than the mechanical pass, because the mechanical pass only verifies cases you already thought of.

step back from the code and answer each of these honestly. write the answer out - forcing yourself to commit it to a message catches the cases where you "kind of know" but haven't actually checked:

1. **re-read the original request.** does what i built actually do that - not "approximately", not "close enough", actually?
2. **trace one real user story end to end in your head.** input lands here, goes through these N steps, output comes out here. at each step, does the behaviour match what a human user would expect? if anything looks like "that can't be right"... it isn't
3. **separate observed from assumed.** list the claims you are about to carry into "done": "the function returns X", "the db has 9 rows", "the endpoint responds 200 with body Y", "the build succeeded", "the log has no errors". for each claim, mark it **observed** (a tool call this session returned that exact result and you read it) or **assumed** (you reasoned it from the code / the test name / the lack of a failure message). every assumption that matters for the outcome must be converted to an observation before you report done. "i ran it, the output was X" beats "reading the code, it should return X" every single time - because the second case can't catch the bug where your mental model of the code is wrong. this is the step that is skipped in almost every "worked locally, broken in reality" failure
4. **think about what the test does NOT cover.** empty input, zero-length array, huge input, concurrent calls on shared state, malformed bytes, timeout mid-operation, network error after a partial write, clock skew, timezone boundary, negative numbers where positive was assumed, unicode, `null`/`None`/nil, permission-denied. for each: does the code do the sensible thing, or panic / corrupt / silently do nothing?
5. **compare to the rest of the codebase.** does this look like how similar things are done here, or did i invent a new pattern? if new, why? good reason or drift?
6. **if a reviewer picked this apart right now, what's the first thing they'd call out?** write it down. fix it before moving to the mechanical pass

a failed logical check always beats a passed mechanical check. green tests on wrong behaviour is worse than red tests on right behaviour. and a "mechanical" pass that stops at "compiled, tests green" without actually reading the output is still a prediction - same failure mode wearing a different shirt.

### mechanical - only after the logical pass

green test = hypothesis. confirm with **independent observations** (tool output you read with your own eyes, not your reasoning about what the output would be):

- compute the expected value with a different query than the runtime uses - if test and runtime share the query, the test proves nothing
- hit the actual endpoint, quote the actual status + one field value in the report, don't paraphrase
- scan logs (`docker logs <c> --since=5m`) for ERROR / WARN / rolled back / retry - exit 0 ≠ no silent failures
- diff before/after for any state change (rows, schema, env, files, registers)
- one regression check on something unrelated that worked an hour ago

local stack not up? start it. "i'll check later" or "the code looks right so it should work" is not done.

non-network services (cli, daemon, library, hardware) - same principle, different tools (run the binary, read stderr / device output, diff filesystem or register state).

## test end-to-end like a user, not like a unit test

unit + verify prove pieces work in isolation. before reporting done, exercise the actual user surface - click through the UI, hit the endpoint with curl, run the CLI with real flags, trigger the daemon as the orchestrator would. read the response with your eyes. ask "does this feel right" - if anything looks off, it is.

if you can't do this (service won't run, no test environment, hardware unavailable), say so explicitly. don't dress up a passed unit test as e2e.

forbidden when reporting done: "it should work", "it'll take effect in 5 minutes", "the test passed so it's fine".
