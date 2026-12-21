---
description: run the full test suite for this project, then verify the results independently.
---

run, in order:

1. detect what's available. check for any of: `make test`, `make test-all`, `pnpm test`, `npm test`, `yarn test`, `pytest`, `cargo test`, `go test ./...`, `bundle exec rspec`. use the first one that exists. if a `Makefile` exists, prefer the make target
2. detect what's running. `docker ps` or `make status`. if integration tests need a stack, start it (`make up-local` or equivalent) before running them
3. run unit tests
4. run integration / e2e tests if a target exists (`make test-smoke`, `make test-integration`, `make test-e2e`)
5. read the output. count failures. quote any error message verbatim

## then verify

a green run is not done. before reporting the suite as passing:

1. open one test file from each package and confirm the assertions match the behaviour they claim. shape: `expect(rows.length).toBe(9)` is fine. `expect(rows).toBeDefined()` alone is not
2. for at least one integration test that hit the database, run an independent `psql -c "SELECT count(*) FROM ..."` and compare to the value the test asserted
3. for at least one e2e test that hit an http endpoint, `curl -i <endpoint>` yourself and confirm status / body
4. read `docker logs --since=5m` for each running service. report any `ERROR`, `WARN`, `failed`, `panic` lines, even if the suite exited 0

see `.claude/rules/testing.md` and `.claude/rules/engineering-standards.md` for the full verify-do-not-trust procedure.

## do not

- do not restart docker containers without asking. the user may have a debug session attached
- do not skip integration tests because "they're slow"
- do not report `ALL TESTS PASSED` if step "then verify" found anything
