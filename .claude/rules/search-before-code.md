# search before code

the pretooluse hook enforces these rules. breaking them is not style - the
hook denies the tool call.

## the contract

| situation | requirement | enforced by |
|---|---|---|
| Edit/Write/MultiEdit on an existing file | a prior `Read` of that exact file in this session | pretooluse hook |
| Edit/Write/MultiEdit creating a new file | a `Grep`, `Glob`, or `Read` in roughly the last 50 tool calls | pretooluse hook |
| modifying code next to existing code | `Read` at least two neighbours before starting | agent discipline |

the existing-file rule is strict: the exact file must be read. the new-file
rule accepts a Read of a neighbour because reading a sibling to match its
shape is the same discipline as grepping.

no escape hatch. if the block feels wrong, fix the hook or the transcript.

## before writing new code - the search sequence

run in order. first match wins. do not skip to step 5.

1. **grep the repo for the concept.** adding rate limiting? grep `rate`, `limit`, `throttle`, `bucket`. already here → extend it
2. **glob for similar filenames.** `**/*rate_limit*`, `**/*retry*`. conventions hide in naming
3. **check the lockfile.** a dep you already ship has no incremental cost
4. **check the language stdlib.** confirm it doesn't already solve it
5. **only then write new.** match the closest existing module's shape: error handling, logging, test layout

## what counts as "existing" - priority order

1. code in this repo
2. a dependency already in the lockfile
3. the language stdlib
4. a well-established library

writing new is priority 5. say why in the commit body - which existing
option was rejected, and on what grounds.

## when external research is required

not every edit needs research. typo, rename, log message - no.

research before any change that **significantly shapes the final output**:

- picking a new library, framework, or external service
- designing a new protocol, schema, or public api
- adopting a new algorithm or data structure
- touching an unfamiliar domain in this codebase
- any change a reviewer might reverse without context
- performance-sensitive work where a benchmark or paper exists

for the actual research flow and trusted-sources list, see
`engineering-standards.md`. this file does not duplicate it.

cite a source in a code comment only when a future reader - without the
commit body - would ask "why was this done this way":

    // ref: https://example.org/rfc-1234 - accessed 2026-04-22

## matching existing patterns

new handler, service, worker - mirror neighbours.

- read at least two neighbours before writing the new one
- mirror error handling, logging, naming, test layout
- wrong pattern in a neighbour? flag in the pr, fix in a separate commit. don't quietly introduce a competing pattern

## blame-shift is not a stop condition

the stop hook detects these and blocks the stop, forcing more work.

| phrase | what to do instead |
|---|---|
| "this is a pre-existing issue" | fix it if it blocks your task; leave a gotcha in AGENTS.md otherwise |
| "not caused by my changes" | verify, then fix if the blocker is yours |
| "should i continue" / "would you like me to continue" | continue. the user asked for the whole task |
| "good stopping point" / "natural stopping point" | no such thing mid-task. finish |
| "let me know if" / "feel free to" | the user already asked. do it |

legitimate stop: a real external blocker (wrong credentials, service down,
decision that genuinely needs the user). state the specific blocker and
what you tried.
