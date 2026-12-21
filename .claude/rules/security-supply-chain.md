---
paths:
  - "package.json"
  - "package-lock.json"
  - "yarn.lock"
  - "pnpm-lock.yaml"
  - ".npmrc"
  - "go.mod"
  - "go.sum"
  - "Cargo.toml"
  - "Cargo.lock"
  - "requirements*.txt"
  - "pyproject.toml"
  - "uv.lock"
  - "deno.json"
  - "deno.jsonc"
  - "deno.lock"
  - "import_map.json"
  - "Dockerfile"
  - "docker-compose*.yml"
  - "compose.yml"
  - "compose.yaml"
  - "renovate.json"
---

# security - supply chain

## lockfile-first dep flow

never run the package-manager `add` command - edit the manifest, refresh the lockfile, commit together.

| ecosystem | install from manifest | never use |
|---|---|---|
| npm | `npm ci` | `npm install <pkg>`, `npm add <pkg>` |
| yarn | `yarn install --immutable` | `yarn add <pkg>` |
| pnpm | `pnpm install --frozen-lockfile` | `pnpm add <pkg>` |
| python (uv) | `uv sync --frozen` | `uv add <pkg>`, `pip install <pkg>` |
| python (pip) | `pip install --require-hashes -r requirements.txt` | `pip install <pkg>` |
| go | `go mod tidy` after editing `go.mod` | `go get <pkg>@<version>` |
| cargo | `cargo build` after editing `Cargo.toml` | `cargo add <pkg>` |
| deno | `deno install` / `deno ci` | `deno add <pkg>` |

`block-dangerous-bash` hook enforces these bans.

## version pinning and cooldowns

- exact versions only - `save-exact=true` in `.npmrc`, `"rangeStrategy": "pin"` in renovate, no `^`/`~` ranges in `deno.json` imports. both npm and renovate settings set in this template
- `min-release-age=7` in `.npmrc` - npm refuses to resolve versions younger than 7 days. deno equivalent: `"minimumDependencyAge": "P7D"` in `deno.json`. vuln override: `npm ci --min-release-age=0`
- renovate cooldowns: 3 days default, 7 days for npm, 0 for vuln-flagged. do not lower without a reason in the commit body
- `ignore-scripts=true` in `.npmrc`. deno blocks lifecycle scripts by default - use `deno approve-scripts` to allowlist packages that genuinely need a postinstall (native modules)
- prefer `jsr:` packages over `npm:` in deno - JSR has no lifecycle scripts and automatic provenance

## pin images and CI components by digest

- container images: `image: foo:1.2.3@sha256:<hex>` everywhere
- gitlab CI `include:` - pin to commit SHA
- github actions - `uses: org/action@<full-sha>  # vX.Y.Z`
- `make security-pins` scans for unpinned references. `# pin-exempt: <reason>` to skip a line

## prefer OIDC over long-lived tokens

- npm / PyPI publishing → Trusted Publishers (OIDC)
- AWS / GCP / Azure CI → OIDC → short-lived creds
- vault → gitlab `id_tokens` → jwt auth
- when a long-lived token is unavoidable: CI variable, **protected**, **masked**, scoped to a specific environment
