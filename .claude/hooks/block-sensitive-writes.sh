#!/usr/bin/env bash
# ---
# name: block-sensitive-writes
# description: blocks writes to .env, credentials, private keys, sql dumps
# event: before-file-write
# can_deny: true
# ---
# pretooluse hook for write|edit|multiedit|notebookedit
#
# input: json on stdin matching the claude code hook schema
#   { "tool_name": "...", "tool_input": { "file_path": "...", ... }, ... }
#
# defense in depth: settings.json `permissions.deny` already blocks the easy
# cases. this hook handles the wildcard exceptions (.env.* but not .env.example,
# *.sql but not init scripts) and gives a clearer claude-facing error message.
#
# exit 2 -> blocks the tool call. stderr is fed back to claude.
# exit 0 -> allow.

set -euo pipefail

INPUT="$(cat)"

# extract file_path. prefer jq, fall back to python3, then grep+sed.
if command -v jq >/dev/null 2>&1; then
  FILE="$(printf '%s' "$INPUT" | jq -r '.tool_input.file_path // empty')"
elif command -v python3 >/dev/null 2>&1; then
  FILE="$(printf '%s' "$INPUT" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("tool_input",{}).get("file_path",""))' 2>/dev/null || echo "")"
else
  FILE="$(printf '%s' "$INPUT" \
    | tr '\n' ' ' \
    | grep -oE '"file_path"[[:space:]]*:[[:space:]]*"[^"]*"' \
    | head -1 \
    | awk -F'"' '{for(i=1;i<=NF;i++) if($i=="file_path"){print $(i+2);exit}}')"
fi

if [ -z "${FILE:-}" ]; then
  exit 0
fi

# normalize windows backslash paths to forward slashes. claude code on windows
# passes file_path with backslashes; without this the glob patterns below
# (*/.env.example, */.git/hooks/*, the sql exempt paths) never match and the
# hook silently allows sensitive writes.
FILE="$(printf '%s' "$FILE" | tr '\\' '/')"

base="$(basename "$FILE")"

# explicit allowlist of files that look sensitive but are intentionally tracked.
case "$FILE" in
  *.env.example|*/.env.example|*.env.sample|*/.env.sample) exit 0 ;;
esac

# load sql exempt paths from shared config (single source of truth).
# falls back to hardcoded list if config missing - backward compat.
EXEMPTIONS_FILE="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || echo '.')}/scripts/security-exemptions.json"
SQL_EXEMPT_PATHS=""
if [ -f "$EXEMPTIONS_FILE" ]; then
  if command -v jq >/dev/null 2>&1; then
    SQL_EXEMPT_PATHS=$(jq -r '.sql_exempt_paths[]' "$EXEMPTIONS_FILE" 2>/dev/null || echo "")
  else
    SQL_EXEMPT_PATHS=$(grep -oE '"[a-zA-Z_/]+"' "$EXEMPTIONS_FILE" | tr -d '"' | grep '/' || echo "")
  fi
fi
if [ -z "$SQL_EXEMPT_PATHS" ]; then
  SQL_EXEMPT_PATHS="docker/postgres/config/init/
templates/sql_init/
migrations/
db/migrate/
prisma/migrations/
alembic/versions/
drizzle/
supabase/migrations/"
fi

reject() {
  echo "BLOCKED by .claude/hooks/block-sensitive-writes.sh: $1" >&2
  echo "  file: $FILE" >&2
  echo "  why: this path matches a sensitive-file pattern in security.md" >&2
  echo "  fix: edit .env.example instead, or move the file outside the protected pattern" >&2
  echo "  asking the user to make the change manually is also an option" >&2
  exit 2
}

case "$base" in
  .env|.env.local|.env.development|.env.staging|.env.production|.env.prod|.env.dev|.env.test|.env.ci)
    reject "writing real env file with secrets"
    ;;
  credentials.json|service-account*.json|gcp-*.json|*-credentials.json)
    reject "writing credentials json"
    ;;
  id_rsa|id_ed25519|id_ecdsa|id_dsa|*.pem|*.key|*.p12|*.pfx|*.jks|*.pkcs12|*.keystore|*.p8|*.mobileprovision|*.provisionprofile)
    reject "writing private key, cert store, or apple signing asset"
    ;;
  .npmrc|.pypirc)
    reject "writing package-registry auth file"
    ;;
  *.sql|*.sql.gz|*.sql.bz2|*.dump|*.pgdump)
    exempt=false
    while IFS= read -r epath; do
      [ -z "$epath" ] && continue
      case "$FILE" in *"$epath"*) exempt=true; break ;; esac
    done <<< "$SQL_EXEMPT_PATHS"
    if [ "$exempt" = false ]; then
      reject "writing sql dump (likely contains pii). put init/migration scripts under an exempt path (see scripts/security-exemptions.json)"
    fi
    ;;
esac

case "$FILE" in
  *.env.*) reject "writing .env.* file. use .env.example for the template" ;;
  */.git/hooks/*) reject "writing into .git/hooks. edit scripts/pre-commit and run make install-hooks" ;;
esac

exit 0
