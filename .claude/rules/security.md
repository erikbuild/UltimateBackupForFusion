# security

## never write or modify these files

if asked to edit one of these, refuse and explain. edit `.env.example` if a new var needs documenting.

- `.env`, any `.env.*` except `.env.example` and `.env.sample`
- `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.jks`, `*.pkcs12`, `*.keystore`
- `*.p8` (app store connect api key), `*.mobileprovision`, `*.provisionprofile`
- `id_rsa`, `id_ed25519`, `id_ecdsa`, `id_dsa`, any ssh private key
- `credentials.json`, `service-account*.json`, `gcp-*.json`, `*-credentials.json`
- `.npmrc` (may contain registry auth tokens). for config-only `.npmrc`, copy `npmrc.template` (ships with js stacks)
- `.pypirc`, `.docker/config.json`
- `*.sql`, `*.sql.gz`, `*.dump`, `*.pgdump` - except under paths listed in `scripts/security-exemptions.json`: `docker/postgres/config/init/`, `templates/sql_init/`, `migrations/`, `db/migrate/`, `prisma/migrations/`, `alembic/versions/`, `drizzle/`, `supabase/migrations/`. to add a new ORM migration directory, edit the JSON - pre-commit and agent hooks read it at runtime
- `.git/hooks/*` - edit `scripts/pre-commit` or `scripts/commit-msg` and run `make install-hooks`

reading these files is fine for debugging. only writes are blocked.

## never commit these patterns

stop and tell the user. do not commit, do not bypass with `--no-verify`.

the exact patterns live in `scripts/lib/secret-patterns.txt`, the one list that pre-commit,
pre-push, the history scan and the env checker all read. it covers:

| provider | secrets |
|---|---|
| aws | access key id, sts session key |
| google | api key (gcp, firebase), oauth access token |
| github | personal access token, oauth, user-to-server, server-to-server, refresh |
| gitlab, npm, huggingface | access tokens |
| slack | bot, user, app and refresh tokens, app-level tokens |
| anthropic, openai | api keys, project keys |
| stripe | live secret and restricted keys |
| vault, sendgrid, brevo | tokens and api keys |
| any | private key blocks: rsa, ec, dsa, openssh, pgp, encrypted pkcs8 |

false positive? move it out of staged diff or replace with `REDACTED`. do not bypass the hook.

## never bypass

- never `--no-verify` on git commit / push
- never `--dangerously-skip-permissions` on claude
- never disable the pre-commit hook to "ship now and fix later"

## docker security checklist

every service block in compose / kustomize must have all of these:

- `security_opt: [no-new-privileges:true]`
- `cap_drop: [ALL]` plus only the caps the process needs
- `deploy.resources.limits` with `cpus` and `memory`
- `healthcheck` (if the service accepts requests or holds state)
- `logging` block with `max-size` and `max-file`
- non-root `USER` in the dockerfile

see the `docker-services` skill for the full required shape.

## auth: default-deny

every new route is deny unless proven safe.

- every protected route has an auth decorator / middleware / guard
- never rely on "nobody will know the url"
- never trust client-set headers (`x-is-admin` etc.) - use server-side session / jwt / service identity
- unauthenticated endpoints stay small and explicit (health, login, static)

## network

### TLS

- outbound: TLS 1.2 minimum, prefer 1.3, never fall back to plain HTTP
- inbound: HSTS in production - `Strict-Transport-Security: max-age=63072000; includeSubDomains; preload`

### required HTTP response headers

| header | value |
|---|---|
| `Strict-Transport-Security` | `max-age=63072000; includeSubDomains; preload` |
| `Content-Security-Policy` | strict, nonce-based; `frame-ancestors 'none'` (or specific) |
| `X-Content-Type-Options` | `nosniff` |
| `Referrer-Policy` | `strict-origin-when-cross-origin` |
| `Permissions-Policy` | minimised - disable everything not used |

### cookies

- `__Host-` prefix, `Secure; HttpOnly; SameSite=Lax` (Strict if no cross-site flow)
- `SameSite=None` always requires `Secure`
- never store auth tokens in `localStorage`

### X-Forwarded-For

XFF is a list, not a value - only trust the rightmost entry added by your proxy. explicit `KnownProxies` / `TrustedProxies` in framework config.

## do not use

- `X-XSS-Protection` - deprecated, can introduce vulns in legacy IE
- `Expect-CT` - deprecated, CT is mandatory
- `Public-Key-Pins` (HPKP) - removed from browsers
- floating major-version tags (`node:20`, `:latest`, `actions/checkout@v4`)
- SLSA provenance as a sole trust gate
- `npm install` (vs `npm ci`) in CI
