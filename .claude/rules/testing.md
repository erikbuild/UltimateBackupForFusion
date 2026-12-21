# testing

## what must be tested

- public api boundaries - http endpoints, exported package functions, db query helpers, cli entry points, device / hardware interfaces
- input validation - happy path **and** rejection cases
- pipeline / state-machine transitions
- regressions: every reported bug gets a test that would have caught it

unit tests live next to the source in the language's convention - `*.test.ts` next to `*.ts`, `*_test.go` next to `*.go`, `#[cfg(test)]` blocks in rust, `test_*.py` under `tests/` or alongside sources. match what the ecosystem already uses. integration tests that need a running dep use testcontainers or the local docker stack.

## patterns

- arrange / act / assert, one blank line between sections
- mock external services (ml apis, third-party http). never hit real ones in unit tests
- db tests: open a transaction in `beforeEach`, roll back in `afterEach`. why: zero cross-test bleed without truncating tables
- snapshot tests are fine for query-builder output and rendered html. review the snapshot diff in pr like any other code

## forbidden test shapes

these are noise, not coverage:

- `expect(result).toBeDefined()` only - does not check the value
- `expect(result).toBeTruthy()` only - does not check the value
- "it does not throw" with no further assertion
- assertions that re-derive the expected value from the same query the runtime uses (e.g. `expect(rows.length).toBe(rows.length)`)

## before committing

- unit suite: `pnpm test` / `npm test` / `cargo test` / `pytest`
- typecheck: `pnpm typecheck` / `tsc --noemit` / `mypy`
- if you touched docker / infra: `make test-smoke`
- if the feature crosses services: e2e smoke against the running local stack

## a green run is not done

a green run means a process exited 0. it does not mean the system did the thing, and it does not mean the tests cover the cases that matter.

two passes after a green run, in this order:

1. **logical / smell test** - step back and reason about it. does the code actually do what was asked? what cases does the test not cover that a real user will hit? llms have reasoning - use it before the mechanical pass. this is where most real bugs get caught
2. **mechanical test** - curl / psql / log scan / before-after diff to confirm your prediction

full detail in `engineering-standards.md` "verify - logical test first, mechanical test second".
