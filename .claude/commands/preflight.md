---
description: pre-commit safety check. validates the working tree is safe to commit.
---

run these checks in order. report a single `PASS` / `FAIL` summary at the end. if anything fails, list exactly what to do to fix it.

1. `git status` - confirm what will be committed
2. `git diff --cached --name-only` - list staged files
3. confirm no `.env`, `.sql`, `.map`, `.pem`, `.key`, `.p12`, `.pfx`, `.p8`, `.mobileprovision`, `.provisionprofile`, `credentials.json`, or `service-account*.json` is staged. exception: `.env.example`, `.env.sample`, files under `docker/postgres/config/init/` or `templates/sql_init/`
4. confirm no staged file is larger than 2 mb
5. scan the staged diff content (`git diff --cached -U0`) for the secret patterns listed in `.claude/rules/security.md`. report exact line numbers for any hit
6. for each modified `.md`, confirm headings are lowercase (writing-style.md rule) and there are no decorative arrows or ascii boxes
7. run `make preflight` if it exists. report stdout and stderr
8. if any service is currently up (check `make status` or `docker ps`), run `make test-smoke` if it exists. otherwise skip with a one-line note

never use `--no-verify` to push past a failure. fix the cause.
