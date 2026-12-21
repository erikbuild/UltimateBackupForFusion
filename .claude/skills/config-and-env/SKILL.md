---
name: config-and-env
description: Adding or changing environment variables and how a service loads configuration. Use when editing `.env*` files, `*.xcconfig`, `config/**`, config-loading code, or when a task mentions env vars / config / secrets / `LOG_LEVEL` / `DATABASE_URL` / feature flags. Covers the `.env` / `.env.example` pair discipline (every var in code must be in `.env.example`), the banner + `# ── section ──` layout for `.env.example`, reading env once at boot into a typed config object, standard var names (`LOG_LEVEL`, `PORT`, `DATABASE_URL`, `FEATURE_*`, `APP_ENV`), secret sourcing (Vault in prod via OIDC, local `.env` gitignored, never real values in `.env.example`), the xcconfig pair for apple platforms, and when to use JSON/YAML/TOML config beyond `.env`.
---

# config and env vars

applies to every service regardless of language. how config enters the app is not per-project.

## the .env pair

- `.env.example` - every var the service reads. committed. sectioned, commented, placeholders for secrets. see the layout below
- `.env` - real values. gitignored. each dev has their own. copy from example on first clone
- when you add a var in code, add it to `.env.example` in the same commit. missing from `.env.example` = the change is not done

## .env.example layout

keep it scannable. banner at the top, sections separated by rule lines, one short comment per var (or per cluster) that says *what it controls*, not *what the var name means*. match this shape:

```bash
# ──────────────────────────────────────────────────────────────
# {{project-name}} - environment variables
# ──────────────────────────────────────────────────────────────
# single source of truth. all docker services load this via env_file.
# copy this to .env and fill in your secrets.
#
#   cp .env.example .env
#   # edit .env to fill in any blank values
#   make bootstrap
# ──────────────────────────────────────────────────────────────

# ── postgres ─────────────────────────────────────────────────
POSTGRES_DB=myproject
POSTGRES_USER=myproject
POSTGRES_PASSWORD=changeme_use_a_strong_password
POSTGRES_PORT=5432

# ── valkey / redis ───────────────────────────────────────────
VALKEY_HOST=localhost
VALKEY_PORT=6379
VALKEY_PASSWORD=changeme_use_a_strong_password

# ── search result cache (L2, shared across pods) ─────────────
# TTL for cached search results in seconds. default: 300 (5 min).
# lower = fresher after ingestion; higher = better hit rate.
# invalidate on demand via POST /api/admin/cache/invalidate.
SEARCH_CACHE_TTL_S=300

# ── logging ──────────────────────────────────────────────────
# one of: trace | debug | info | warn | error
# semantics: see the observability skill
LOG_LEVEL=info
```

rules for the layout:

- the banner explains what the file is and how to use it
- every section gets a `# ── name ──` header. group related vars under one section
- single vars get an inline default. clusters (4+ related vars) can share a comment block above them
- comments say **what the var controls**, not "the database password" (the var name already says that). prefer: "lower = fresher results, higher = better hit rate"
- secrets ship with an obviously-fake placeholder (`changeme_use_a_strong_password`, `your-token-here`, empty string). never a real value, never a leaked value
- alphabetise within a section when the order doesn't matter. put required vars first when it does

## read env once, at boot

do not scatter `process.env.X` / `os.getenv("X")` / `ENV["X"]` across the codebase. it hides what the service actually reads and turns typos into silent nulls.

at boot, parse into a typed config object. every other module imports the config, not the raw env. required vars that are missing cause boot to fail with a clear error that lists every missing name at once - not one at a time.

for small services (e.g. a single-binary daemon that reads 3-4 vars) a typed config object is overkill; reading the 3 vars at startup into locals is fine. for anything bigger, use the config object.

## standard var names (when applicable)

| var | meaning | default |
|---|---|---|
| `LOG_LEVEL` | log verbosity - see the observability skill | `info` |
| `PORT` / `HOST` | http listen port / bind address | service-specific / `0.0.0.0` in containers |
| `DATABASE_URL` | full connection string including creds | required if used |
| `VALKEY_URL` / `REDIS_URL` | full connection string | required if used |
| `FEATURE_<NAME>` | boolean feature flag. `true` = on, anything else = off | `false` |
| `APP_ENV` | `development` / `staging` / `production` | dev |

only branch on `APP_ENV` for logging / telemetry verbosity. business logic that differs between staging and prod is a bug waiting to happen.

## secrets

- **staging / prod**: minted at pod start from vault via gitlab CI's OIDC flow (short-lived JWT → vault token → env vars). never stored in gitlab CI variables or in the image. setup details: gitlab + vault upstream docs, not duplicated here
- **local dev**: in the developer's own `.env`, gitignored
- **never**: a real value in `.env.example`, `.env.staging` / `.env.prod` files in the repo, secrets in image layers, secrets in logs

## config file formats beyond .env

use `json` / `yaml` / `toml` only when the config has structure env vars can't express (deeply nested, arrays of structs, per-env overlays). parse at boot, validate, fail fast on missing required fields. secrets still come from env - don't mix them into the file.

## xcconfig (apple platforms)

the `.env` pair discipline, translated:

- `Config.xcconfig` - committed. build settings, bundle id suffixes, non-secret endpoints. when a build setting is added, it lands here in the same commit
- `Config.local.xcconfig` - gitignored. machine-local overrides, pulled in via `#include? "Config.local.xcconfig"` so a missing file is not an error
- secrets never go in xcconfig, `Info.plist`, or source. runtime secrets come from the keychain or the backend. a key that must ship inside the binary is not a secret - it will be extracted - treat it as config and scope it server-side
- signing assets (`*.p8`, `*.mobileprovision`, `*.provisionprofile`) never enter the repo - the patterns in `security.md` block them
