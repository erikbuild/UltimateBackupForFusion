---
name: scaffold-agents-md
description: populating AGENTS.md with project-specific knowledge. activate when AGENTS.md has unfilled sections (contains `<!-- no entries yet -->` or `{{placeholder}}`), or when the user asks to bootstrap, populate, or update AGENTS.md. covers fresh-vs-mature detection, interview questions, and writing rules for invariants, gotchas, workflows, and domain terms.
---

# scaffold agents.md

`AGENTS.md` captures what an agent cannot figure out from reading the code: invariants, gotchas, workflows, domain terms, accumulated team knowledge.

## step 1 - detect the state

classify the repo as **fresh** or **mature**:

| signal | fresh | mature |
|---|---|---|
| real commits (exclude `checkpoint:`, `wip:`, `infra: initial template`) | 0-3 | 4+ |
| source files outside the template | none / near-empty | real code in `src/`, `app/`, `lib/` |
| `package.json` / `go.mod` / `Cargo.toml` / `pyproject.toml` | missing or only placeholders | exists with real dependencies |
| `docker-compose*.yml` services | none or placeholders | real services |
| `docs/` directory | empty / missing | has changelogs, migration docs |

3+ signals in one direction = that classification. if ambiguous, ask the user.

## step 2 - read what the repo already tells you

before asking anything, read:

- `README.md` (if exists)
- `package.json`, `Cargo.toml`, `go.mod`, `pyproject.toml` - runtime, deps
- `Makefile` - commands
- `docker-compose*.yml`, `docker/` - services, ports
- `.env.example` - env vars
- `.git/config` - remote origin
- `docs/` - existing docs
- `AGENTS.md` - already-filled sections (never overwrite)
- for **mature** repos: `git log --oneline --no-merges -50` - scan for `fix:` / `incident:` / `revert:` commits

## step 3 - interview

send ONE message. batch every question. accept "skip" for any of them.

### fresh mode (under 5 questions)

1. project name (if different from directory)
2. one sentence - what will this project do, who will use it?
3. gitlab / github project URL
4. (optional) known URLs: prod, staging, argocd, vault, manifest repo
5. (optional) sibling repos

### mature mode (richer questions)

1. purpose - one sentence. offer a candidate from README to confirm or rewrite
2. invariants - up to 3 cross-cutting rules that would cause silent bugs if broken
3. recent gotchas - reference specific `fix:`/`incident:` commits from git log, ask about non-obvious root causes
4. non-obvious workflows - adding an adapter, running a migration, recovering from a stuck job
5. domain terms - project-specific words with particular meanings
6. recent decisions - design choices from last 6 months a new person would reverse without context
7. URLs not already known - prod, staging, argocd, vault, manifest repo, deploy notification channel
8. sibling repos - list candidates from filesystem, ask to confirm

## step 4 - write AGENTS.md

- real answers: write in proper shape (gotchas use symptom/why/fix; workflows use numbered steps; shared-memory items are dated)
- skipped answers: insert `<!-- no entries yet -->` under the heading. keep the heading for structure
- never invent entries the user didn't mention
- never overwrite existing filled-in entries
- delete the branding section if not a UI project
- preserve permanent scaffolding sections verbatim

## step 5 - commit

```
git add AGENTS.md
git commit -m "docs(bootstrap): populate agents.md

<body: e.g. 'fresh-clone mode - title and purpose only' or
'mature-repo mode - 3 invariants, 2 gotchas, adapter-add workflow'>"
```

## rules

- do not ask about stack/framework versions - derive from code
- do not ask about ports or env vars - derive from docker-compose and .env.example
- do not ask about file layout - read it
- do not invent entries. skipped = empty marker, not fabricated content
- batch all questions into one message. no ping-pong

## what NOT to put in AGENTS.md

- framework versions, file layout, command tables, env var tables, port tables - the agent derives these from code. those belong in README.md for humans
- "write clean code", "follow semver", "use tests" - self-evident
- long tutorials or explanations - AGENTS.md is a reference, not a manual
