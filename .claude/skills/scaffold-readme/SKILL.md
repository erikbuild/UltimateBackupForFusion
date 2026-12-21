---
name: scaffold-readme
description: scaffolding README.md from the embedded skeleton. activate when README.md does not exist, still contains {{placeholders}}, or the user asks to scaffold or regenerate it. covers deriving values from AGENTS.md and repo introspection, writing the skeleton, filling sections, and pruning what does not apply.
---

# scaffold readme

## when to activate

- `README.md` does not exist
- `README.md` contains `{{placeholders}}`
- user asks to scaffold or regenerate the README

## step 1 - gather values

before touching the file, collect these from the repo:

| value | how to derive |
|---|---|
| project name | directory name, or `name` in package.json / Cargo.toml |
| purpose | from AGENTS.md or ask user |
| repo URL | `.git/config` remote origin, or ask user |
| prod/staging/local + dashboard URLs | from AGENTS.md or ask user |
| make commands | read `Makefile`, list its targets |
| env vars | read `.env.example` |
| key files | the few files a new reader opens first: entrypoint, config loader, core service |
| compose variants | list `docker-compose*.yml` / `compose*.yml` files |
| project structure | `ls` top-level directories, describe each in one line |
| sibling repos | from AGENTS.md or ask user |

## step 2 - write the skeleton

when `README.md` does not exist, start from this skeleton. it follows the doc
structure in `writing-style.md`. when a README with `{{placeholders}}` exists,
work with what is there instead of replacing it. when the user asks to
regenerate a filled README, rebuild on the skeleton and carry over the content
that is still true.

```markdown
# {{project-name}}

{{one-paragraph purpose - what it does, who uses it, how the pieces relate}}

## links

| what | where |
|---|---|
| repo | {{repo-url}} |
| prod | {{prod-url}} |
| staging | {{staging-url}} |

## commands

| command | does |
|---|---|
| `make {{target}}` | {{what it does}} |

## env vars

| var | required | default | description |
|---|---|---|---|
| `{{VAR}}` | {{yes/no}} | {{default}} | {{what it controls}} |

## key files

| path | purpose |
|---|---|
| `{{path}}` | {{one line}} |

## project structure

{{one line per top-level directory}}
```

## step 3 - fill from the repo

- **links**: one row per URL gathered in step 1 - the skeleton shows three rows, add
  more (local, dashboards, vault, manifest repo) as you have them
- **commands**: one row per Makefile target, description from what the target does
- **env vars**: one row per var in `.env.example`, description from its comment. mark
  required when the service fails to boot without it; when unclear, ask
- **key files**: one row per file gathered in step 1, one line on why a reader starts there
- **compose variants**: if more than one compose file exists, add a section summarizing
  what each adds
- **project structure**: list top-level dirs, one-line description each
- **sibling repos**: add a section only if any were gathered in step 1

## step 4 - prune

- delete rows and sections that don't apply: no Makefile means no commands table, no
  `.env.example` means no env vars table, no staging means the row goes
- never leave a `{{placeholder}}` in the final file - fill it or delete its row

## step 5 - commit

```
git add README.md
git commit -m "docs: scaffold readme

populated from AGENTS.md answers and repo introspection."
```

## rules

- never leave unfilled `{{placeholders}}` in the final file
- derive everything you can from the repo before asking the user
- delete sections that don't apply rather than leaving them empty
- batch any questions into one message
