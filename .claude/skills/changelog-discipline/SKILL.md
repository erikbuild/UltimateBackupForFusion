---
name: changelog-discipline
description: Deciding whether a change needs a changelog entry or migration doc, and the format. Use when editing `docs/CHANGELOG.md`, creating a file under `docs/migrations/`, or shipping a change a user / operator / sibling-repo dev would notice - new env var, schema migration, breaking API, new required infra, new endpoint, removed endpoint. Skip for pure refactors, internal renames, doc typos, dependency bumps with no behaviour change. Covers the two-file split (rolling `CHANGELOG.md` + dated migration docs for changes needing dev/ops action), the `## YYYY-MM-DD` + `### added / changed / fixed / removed` structure, the required sections of a migration doc (what+why / env+config table / migration steps local+staging+prod / affected repos+files / rollback), and the "commit changelog with the code, not as a follow-up" rule.
---

# changelog discipline

## when to log

- log it: any change a user, operator, or sibling-repo dev would notice
- don't log it: pure refactor, internal rename, doc typo, dependency bump with no behaviour change

## two files

| file | for |
|---|---|
| `docs/CHANGELOG.md` | rolling log, every notable change |
| `docs/migrations/YYYY-MM-DD-<slug>.md` | one file per change that needs dev or ops action: new env vars, schema, new service, breaking api, new required infra |

## changelog format

group under a `## YYYY-MM-DD` heading for today's date. one bullet per logical change. reference the area so the reader knows where to look.

```markdown
## 2026-04-20

### added
- api: `/v1/spellcheck` endpoint backed by sidecar

### changed
- workers: chunking now uses semantic boundaries from entity model

### fixed
- dashboard: race in synonym save that dropped half the payload

### removed
- orchestrator: `/runs/all` endpoint (use `/runs?scope=all`)
```

link the pr or commit only when it adds context. otherwise keep the bullet short.

## migration doc must contain

1. **what changed and why** - 2-3 sentences
2. **env / config table** - `var | required | default | description`
3. **migration steps** - local, staging, prod
4. **affected repos and files**
5. **rollback plan** if non-trivial

a schema change is never "just" a schema change. it usually means init sql + running local db + staging configmap + staging db. all four go in the doc.

## changelog trailer (enforced by hook)

every commit with a bump-worthy prefix (`feat`, `fix`, `perf`, `schema`, `infra`) must include a `Changelog:` git trailer at the end of the commit message body. the `commit-msg` hook rejects commits without one.

allowed values:

| trailer | when |
|---|---|
| `Changelog: added` | new feature or capability |
| `Changelog: changed` | modification to existing behaviour |
| `Changelog: fixed` | bug fix |
| `Changelog: removed` | removed feature or endpoint |
| `Changelog: security` | security-related fix |
| `Changelog: deprecated` | feature marked for removal |
| `Changelog: performance` | performance improvement |

non-bump prefixes (`docs`, `test`, `chore`, `refactor`, `style`, `wip`, `checkpoint`) are exempt.

example:

```
fix: resolve connection pool exhaustion

users hitting /v1/upload with a zero-byte body were getting a 500.
the handler assumed req.body always had a file field.

Changelog: fixed
```

the trailers are machine-readable: `git log --format="%(trailers:key=Changelog,valueonly)"` lists them, so release tooling can build a per-commit coverage table and flag commits missing a trailer as gaps.

## commit the changelog with the code

same commit as the code change, not a follow-up. one atomic unit.

for a multi-repo change: changelog entry rides with the last commit that completes the change. reference the sibling commits by short sha in the entry.

## agent workflow - changelog as part of every bump-worthy commit

this section is the contract for the coding agent. the agent is the primary author of commits in this workflow, and changelog prose is the agent's responsibility - not a follow-up task the human remembers to do.

### when a commit uses a bump-worthy prefix

every time you commit with `feat:`, `fix:`, `perf:`, `schema:`, or `infra:`:

1. **before staging and committing**, open `docs/CHANGELOG.md`
2. find or create the `## YYYY-MM-DD` heading for today's date (newest first, before any existing `##` heading)
3. find or create the matching `### <category>` subsection (`added`, `changed`, `fixed`, `removed`, `security`, `deprecated`, `performance`) - the category matches the `Changelog:` trailer value you'll use
4. add one bullet summarising the change. format: `- <area>: <what changed>`. keep it to one line. the audience is a human reading release notes, not a git log - write prose, not a commit subject
5. stage `docs/CHANGELOG.md` alongside the code files
6. commit with the `Changelog:` trailer in the message body

### what the bullet should look like

good - reads as release notes:
```markdown
### changed
- cnpg: bump cloudnative-pg chart to 1.4.2, pin postgresql 18 image
```

bad - just echoes the commit subject:
```markdown
### changed
- bump cnpg chart to 1.4.2 and pin postgresql 18
```

bad - too vague:
```markdown
### changed
- updated dependencies
```

### grouping multiple commits under one date

if you make several bump-worthy commits on the same day, they all go under the same `## YYYY-MM-DD` heading but may land in different `###` subsections. do not create duplicate date headings.

### creating docs/CHANGELOG.md if it doesn't exist

if the file doesn't exist yet, create it:

```markdown
# changelog
```

then add the first date heading and entry as described above.

### non-bump commits

commits with `docs:`, `test:`, `chore:`, `refactor:`, `style:`, `wip:`, `checkpoint:` prefixes do not require a changelog entry or trailer. skip this workflow for those.
