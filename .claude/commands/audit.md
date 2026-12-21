---
description: repo-wide security audit. scans tracked content, gitignore, secrets, and docker baseline.
---

run these checks. for each finding, give: severity (`CRITICAL` | `HIGH` | `MEDIUM` | `LOW`), the file/location, the exact remediation command.

## 1. tracked sensitive files

- `git ls-files '*.env'` - should be empty (only `.env.example` is allowed, but it's not matched by this glob unless the user committed `foo.env`). also check `git ls-files '.env'`, `git ls-files '.env.*' | grep -v '\.example$'`
- `git ls-files '*.sql' '*.sql.gz' '*.dump' '*.pgdump'` - only init/migration paths allowed
- `git ls-files '*.pem' '*.key' '*.p12' '*.pfx' '*.jks' '*.p8' '*.mobileprovision' '*.provisionprofile'`
- `git ls-files '*credentials*.json' '*service-account*.json' '*gcp-*.json'`
- `git ls-files '*.map'` - source maps must not be tracked
- `git ls-files | xargs -I{} test -f {} && find . -type f -name id_rsa -o -name id_ed25519 -o -name id_ecdsa`

each hit is `CRITICAL`. remediation: `git rm --cached <file>`, add the pattern to `.gitignore`, rotate the secret if it was a real one, write an incident note per `security.md`.

## 2. gitignore coverage

confirm `.gitignore` contains entries for every category in `.claude/rules/security.md` "never write or modify these files". missing entries are `HIGH`.

## 3. secret scan on full history

scan every commit reachable from any ref with the shared pattern list in
`scripts/lib/secret-patterns.txt`, the one pre-commit and pre-push read:

```bash
bash scripts/audit/check-secret-history.sh
```

exit 1 lists each hit as `<commit>:<file>`; each hit is `CRITICAL`. rotation + history rewrite
per `security.md` step-by-step. exit 2 means git could not read all of history, so the scan is
incomplete: report it as `HIGH` with git's message, never as clean.

## 4. docker baseline

for every service block in `docker-compose.yml` and `docker/**/*.yml`:

- confirm `security_opt: [no-new-privileges:true]`
- confirm `cap_drop: [ALL]`
- confirm `deploy.resources.limits` has both `cpus` and `memory`
- confirm a `healthcheck` block exists
- confirm `logging` has `max-size` and `max-file`
- confirm no `privileged: true`, no `network: host`, no `pid: host`
- confirm image tag is pinned (no `:latest`)

each missing item is `MEDIUM`. each `privileged: true` or `network: host` is `HIGH`.

## 5. .env.example

read `.env.example`. confirm no value looks like a real secret (matches any pattern from section 3). example values should be obviously fake: `your-key-here`, `changeme`, `<token>`. real-looking values are `HIGH`.

## 6. report

at the end, output a table:

| severity | finding | location | fix |
|---|---|---|---|

if everything passes, say `audit clean - N services scanned, M files reviewed, 0 findings` with the actual numbers.
