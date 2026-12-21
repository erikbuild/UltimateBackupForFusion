---
description: first-run (or nth-run) interview that populates AGENTS.md and scaffolds README.md as needed. detects fresh-project vs mature-project state and asks the right questions for each.
---

`AGENTS.md` captures what an agent cannot figure out from reading the code: invariants, gotchas, workflows, domain terms, accumulated team knowledge. This command scaffolds it.

**The amount of interview depends on the state of the repo.** A fresh clone of the template has nothing to describe yet. An established project has real bug history, real architectural decisions, real vocabulary. Ask accordingly.

## step 0 - detect the state

Classify the repo as **fresh** or **mature**. Use these signals:

| signal | fresh | mature |
|---|---|---|
| number of real commits (exclude `checkpoint:`, `wip:`, `infra: initial template`, `docs(bootstrap):`) | 0-3 | 4+ |
| source files outside the template | none / near-empty | real code in `src/`, `app/`, `backend/`, `lib/`, etc. |
| `package.json` / `go.mod` / `pyproject.toml` / `Cargo.toml` | doesn't exist, or only template placeholders | exists with real dependencies the project actually uses |
| `docker-compose*.yml` services | none, or only placeholders | real services with custom images / configs |
| `docs/` directory | empty / doesn't exist | has migration docs, changelogs, onboarding notes |

If 3+ signals point to **fresh**, treat it as fresh. If 3+ point to **mature**, treat it as mature. If it's ambiguous, ask the user:

> is this a brand new project or one that's been going for a while? it changes which questions are worth asking right now.

Existing entries in `AGENTS.md` that are already filled in (not `{{placeholder}}`) are never overwritten - only appended to.

## step 1 - read what the repo already tells you

Before asking the user anything:

- `README.md` at the root (project-level, if it exists - may or may not)
- `package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`, `Gemfile` - runtime, deps
- `Makefile` - commands
- `docker-compose*.yml`, `docker/` - services, ports
- `.env.example` - env vars
- `.git/config` - remote origin (GitLab vs GitHub vs other)
- `docs/` - anything the team already wrote down
- `AGENTS.md` itself - already-filled sections
- For **mature** repos only: `git log --oneline --no-merges -50` - scan for `fix:` / `incident:` / `revert:` commits; those point to real gotchas worth asking about

## step 2 - interview (fresh mode)

Send ONE message. Keep it under 5 questions. Accept "skip" for any of them.

```
fresh-clone detected. i'll ask the minimum to set up AGENTS.md and README.md,
then leave the gotcha / invariant sections empty with markers. come back and
run /bootstrap-project again once the project has matured - the command is
additive, it won't wipe what's already there.

1. project name (if different from the directory name):
2. one sentence - what will this project do, who will use it?
3. gitlab / github project url (e.g. https://gitlab.com/org/my-project):
4. (optional) any URLs you already know: prod, staging, argocd, vault, manifest repo. skip if TBD.
5. (optional) sibling repos if this is part of a larger system, else skip.

skip anything you don't have yet.
```

## step 2 - interview (mature mode)

Send ONE message. The questions are richer because there's real material to anchor them to.

```
i've read the repo. here's what i'll ask before writing AGENTS.md. answer
what applies; "skip" is fine on any of them. the file grows - we don't need
to capture everything today.

1. purpose: one sentence - what does this project do, who uses it, what
   business problem does it solve?
   (candidate from README: "...", confirm or rewrite)

2. invariants: give me up to 3 cross-cutting rules that would cause a silent
   bug if broken. examples: "all timestamps are UTC", "money is always
   integer cents", "orders go through OrderRepository". what are the
   equivalents here?

3. recent gotchas: i scanned git log and saw these fix/incident commits
   worth asking about:
     - <short sha> <subject>
     - <short sha> <subject>
     - <short sha> <subject>
   what was the non-obvious root cause for each? these become the first
   gotcha entries.

4. non-obvious workflows: is there a thing - adding an adapter, running a
   migration, bumping an image, recovering from a stuck job - where the
   "right way" is not obvious from reading the code?

5. domain terms: any project-specific words that have a particular meaning
   here and get confused with something else?

6. recent decisions worth remembering: any design choice from the last 6
   months that a new person would reverse without knowing why? one-liner +
   approximate date if you have it.

7. URLs i don't already have: prod, staging, argocd, vault, manifest repo,
   slack channel for deploy notifications. (i already know: <list>)

8. sibling repos: list any, or "none". (candidates from ../ in the file
   system: <list>, confirm which are siblings.)
```

## step 3 - write AGENTS.md

For every section:

- if the user gave a real answer, write it in the right shape (gotchas use symptom/why/fix/not-this; workflows use numbered steps; shared memory items are dated)
- if the user said skip, insert a literal HTML comment: `<!-- no entries yet -->` under the section heading. Keep the heading so the structure is preserved for future passes
- NEVER invent invariants or gotchas the user didn't mention
- delete the HTML template comment block at the top of `AGENTS.md`
- delete the "branding" section if this isn't a UI project
- preserve the `## for agents that are not claude code`, `## rules for claude code` sections and the bottom HTML comment block (the "how to grow this file" guidance) verbatim - those are permanent scaffolding

## step 4 - offer to scaffold README.md

If the repo's `README.md` does not exist, OR it still contains `{{placeholders}}`, offer:

> want me to scaffold README.md? i'll use the URLs and purpose i already have from AGENTS.md; you'll confirm the rest.

If yes, follow the `scaffold-readme` skill (`.claude/skills/scaffold-readme/SKILL.md`), seeding step 1 with the answers already given in AGENTS.md (purpose, project name, URLs).

If the user says skip, don't create the file.

## step 5 - commit

One commit per scaffolded file. Follow the commit body rule in `.claude/rules/git-discipline.md` - real body that explains what and why.

```bash
git add AGENTS.md
git commit -m "docs(bootstrap): fill agents.md for this project

<body: e.g. 'fresh-clone mode - title and purpose only; gotchas and
invariants marked as empty for later'>
<or: 'mature-repo mode - captures 3 invariants, 2 recent gotchas, the
adapter-add workflow, 4 domain terms, 2 dated decisions'>"

# README.md is committed by the scaffold-readme skill's own commit step
```

## step 6 - show the user

Summarise what was created and what's still empty.

> scaffolded: AGENTS.md (fresh mode - title + purpose only), README.md.
> empty-with-markers: invariants, gotchas, workflows, domain terms.
> run /bootstrap-project again after you've built some of the project - it's additive, won't overwrite what's there.

## rules for this interview

- do not ask about stack / framework / runtime versions - derive from the code
- do not ask about ports or env vars - derive from `docker-compose*.yml` and `.env.example`
- do not ask about the file layout - `ls` it
- do not ask about branding colours / fonts - derive from `tailwind.config.*`, `theme.css`, or ask once if a UI project and not derivable
- do not invent entries. skipped = empty marker, not fabricated content
- batch every question into one message. do not ping-pong

## what NOT to put in AGENTS.md

- framework / runtime versions, file layout, command tables, env var tables, port tables, URL lists, architecture diagrams - the agent derives these from the code. those belong in `README.md` for humans
- "write clean code", "follow semver", "use tests" - self-evident
- long tutorials or explanations. AGENTS.md is a reference, not a manual
