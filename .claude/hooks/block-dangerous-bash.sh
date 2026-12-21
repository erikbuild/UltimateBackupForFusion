#!/usr/bin/env bash
# ---
# name: block-dangerous-bash
# description: blocks destructive commands (rm -rf, --no-verify, npm add, force-push, git config writes)
# event: before-shell
# can_deny: true
# ---
# pretooluse hook for Bash
#
# input: json on stdin
#   { "tool_name": "Bash", "tool_input": { "command": "...", ... }, ... }
#
# defense in depth on top of permissions.deny rules. catches argument variants
# that text patterns can miss.
#
# exit 2 -> blocks the call. exit 0 -> allow.

set -euo pipefail

INPUT="$(cat)"

if command -v jq >/dev/null 2>&1; then
  CMD="$(printf '%s' "$INPUT" | jq -r '.tool_input.command // empty')"
elif command -v python3 >/dev/null 2>&1; then
  CMD="$(printf '%s' "$INPUT" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("tool_input",{}).get("command",""))' 2>/dev/null || echo "")"
else
  CMD="$(printf '%s' "$INPUT" \
    | tr '\n' ' ' \
    | grep -oE '"command"[[:space:]]*:[[:space:]]*"[^"]*"' \
    | head -1 \
    | awk -F'"' '{for(i=1;i<=NF;i++) if($i=="command"){print $(i+2);exit}}')"
fi

if [ -z "${CMD:-}" ]; then
  exit 0
fi

reject() {
  echo "BLOCKED by .claude/hooks/block-dangerous-bash.sh: $1" >&2
  echo "  command: $CMD" >&2
  echo "  why: matches a destructive pattern. confirm with the user first or rewrite to be reversible" >&2
  exit 2
}

# normalise: drop quote characters, then collapse whitespace. the shell
# reassembles --dangerously-"bypass-..." into one flag before exec, so a scan
# of the raw string misses it while the kernel still sees the real thing.
# variable expansion ($F-bypass-...) stays out of reach of any text scan
norm="$(printf '%s' "$CMD" | tr -d '\042\047' | tr -s ' \t')"

# absolute disasters
case "$norm" in
  *"rm -rf /"*|*"rm -rf /*"*|*"rm -rf ~"*|*"rm -rf ~/*"*|*"rm -rf \$HOME"*) reject "rm -rf against home or root" ;;
  *":(){"*) reject "fork bomb" ;;
  *"dd "*"of=/dev/sd"*|*"dd "*"of=/dev/nvme"*|*"dd "*"of=/dev/disk"*) reject "dd to a block device" ;;
  *"mkfs."*|*"mkfs "*) reject "filesystem format" ;;
  *"chmod 777"*|*"chmod -R 777"*) reject "world-writable chmod" ;;
esac

# remote-script execution
case "$norm" in
  *"curl "*"|"*" sh"*|*"curl "*"|"*" bash"*) reject "curl piped to shell" ;;
  *"wget "*"|"*" sh"*|*"wget "*"|"*" bash"*) reject "wget piped to shell" ;;
esac

# text-carrying commands. a first word that only emits or writes text cannot
# execute the flag it carries, so naming one in a changelog entry or a doc
# heredoc is not an attempt to use it. deliberately NOT on this list:
# interpreters (`python3 - <<PY`, `bash <<EOF` execute what they carry) and
# git (git is the thing that executes the commit-hook bypass). the test runs on
# the part before `<<`, since a heredoc body is data, and the carve-out is
# refused when that part chains into something that can execute
head="${norm%%<<*}"
carries_text_only=0
case "$head" in
  "echo "*|"printf "*|"cat "*|"tee "*)
    case "$head" in
      *'|'*|*';'*|*'&'*|*'`'*|*'$('*) ;;
      *) carries_text_only=1 ;;
    esac ;;
esac

if [ "$carries_text_only" -eq 0 ]; then
  # git footguns
  case "$norm" in
    *"--no-verify"*) reject "--no-verify bypasses commit hooks" ;;
    *"--dangerously-skip-permissions"*) reject "claude permission bypass flag" ;;
    *"--dangerously-bypass-approvals-and-sandbox"*) reject "codex approvals + sandbox bypass flag" ;;
    *"--dangerously-bypass-hook-trust"*) reject "codex hook-trust bypass flag" ;;
    *"git push "*"--force"*|*"git push "*" -f"*|*"git push -f"*) reject "force push" ;;
    *"git reset --hard "*) reject "git reset --hard discards uncommitted work without confirmation" ;;
    *"git filter-branch"*|*"git filter-repo"*) reject "history rewrite. confirm scope with user" ;;
    *"git config "*) reject "git config write. ask the user before changing repo or global git config" ;;
  esac
fi

# infra destruction
case "$norm" in
  *"docker compose"*"down -v"*|*"docker compose"*"down --volumes"*) reject "compose down with volumes (data loss)" ;;
  *"docker volume rm "*|*"docker volume prune"*) reject "docker volume removal" ;;
  *"docker system prune"*) reject "docker system prune (purges images/containers)" ;;
  *"kubectl delete ns "*|*"kubectl delete namespace "*) reject "kubectl namespace deletion" ;;
  *"kubectl delete pv "*) reject "kubectl persistent-volume deletion" ;;
  *"helm uninstall "*"prod"*) reject "helm uninstall in production-shaped namespace" ;;
  *"terraform destroy -auto-approve"*|*"tofu destroy -auto-approve"*) reject "non-interactive infra destroy" ;;
esac

# database destruction - the April 2026 PocketOS incident: an agent deleted a
# production database + all backups in 9 seconds. scan for destructive SQL, but
# ONLY when the command actually drives a database client. matching these
# keywords anywhere in the command line false-positives on text that merely
# CONTAINS them - a `git commit -m "...truncate..."` message was being blocked.
# so: skip commands that only carry text (git/echo/printf), and otherwise only
# scan when a known db client (or a .sql file) is in play.
sql_context=0
case "$norm" in
  "git "*|"echo "*|"printf "*) sql_context=0 ;;  # carry text, never execute sql
  *psql*|*mysql*|*mariadb*|*sqlite3*|*mongosh*|*mongo\ *|*cockroach*|*clickhouse*|*pgcli*|*mycli*|*usql*|*.sql*)
    sql_context=1 ;;
esac
if [ "$sql_context" = 1 ]; then
  upper_cmd="$(printf '%s' "$CMD" | tr '[:lower:]' '[:upper:]')"
  case "$upper_cmd" in
    *"DROP DATABASE"*|*"DROP SCHEMA"*|*"DROP TABLE"*) reject "destructive sql: DROP against a database. take a backup first, confirm with the user" ;;
    *"TRUNCATE TABLE"*) reject "destructive sql: TRUNCATE against a database. take a backup first, confirm with the user" ;;
  esac
  # DELETE FROM without WHERE - mass deletion
  if printf '%s' "$upper_cmd" | grep -qE 'DELETE\s+FROM\s+\S+\s*$|DELETE\s+FROM\s+\S+\s*;'; then
    reject "DELETE FROM without WHERE clause deletes all rows. add a WHERE clause, or take a backup and confirm with the user"
  fi
fi

# supply-chain footguns: package-manager add-without-manifest-edit. forces
# the edit-manifest -> install-from-manifest flow. the alternative is what
# Shai-Hulud (Sep 2025) and ua-parser-js (2021) used: `npm install <pkg>`
# pulls a typosquat / compromised version with a malicious post/preinstall
# script before the dev sees it in package.json. see .claude/rules/security.md
# (supply-chain section).
#
# allows: `npm ci`, `npm install` with no positional args, `npm install --foo`,
# `npm test`, `npm run ...`, `pnpm install --frozen-lockfile`, etc.
# Reject common directory prefixes and chained forms before the exact-command
# parser below. These are semantically the same package-manager operations.
if printf '%s' "$norm" | grep -Eq '(^|(&&|;|\|\|) )npm --prefix [^ ]+ (install|i|add) +[^ -]|(^|(&&|;|\|\|) )npm (install|i|add) +[^ -]'; then
  reject "npm add <pkg> bypasses package.json review. edit the manifest, then install from it"
fi
if printf '%s' "$norm" | grep -Eq '(^|(&&|;|\|\|) )(yarn add|pnpm add|uv add|cargo add|pip3? install) +[^ -]'; then
  reject "package-manager add bypasses manifest review. edit the manifest, then install from it"
fi
case "$norm" in
  "npm install "* | "npm i "* | "npm add "*)
    after="${norm#npm }"
    after="${after#install }"; after="${after#i }"; after="${after#add }"
    has_positional=0
    for w in $after; do
      case "$w" in
        -*) ;;             # flag
        *)  has_positional=1; break ;;
      esac
    done
    if [ "$has_positional" -eq 1 ]; then
      reject "npm add <pkg> bypasses package.json review (typosquat / postinstall risk). edit package.json by hand, then 'npm ci' or 'npm install' with no args to refresh the lockfile. supply-chain rule in .claude/rules/security.md"
    fi
    ;;
  "yarn add "*)  reject "yarn add bypasses package.json review (typosquat / postinstall risk). edit package.json, then 'yarn install --immutable'. see .claude/rules/security.md" ;;
  "pnpm add "*)  reject "pnpm add bypasses package.json review (typosquat / postinstall risk). edit package.json, then 'pnpm install --frozen-lockfile'. see .claude/rules/security.md" ;;
  "uv add "*)    reject "uv add bypasses pyproject.toml review. edit pyproject.toml, then 'uv sync --frozen'. see .claude/rules/security.md" ;;
  "cargo add "*) reject "cargo add bypasses Cargo.toml review. edit Cargo.toml, then 'cargo build' refreshes Cargo.lock. see .claude/rules/security.md" ;;
  "pip install "*)
    after="${norm#pip install }"
    has_positional=0
    for w in $after; do
      case "$w" in
        -*) ;;
        *)  has_positional=1; break ;;
      esac
    done
    if [ "$has_positional" -eq 1 ]; then
      reject "pip install <pkg> bypasses requirements.txt review. edit requirements.txt, then 'pip install --require-hashes -r requirements.txt'. see .claude/rules/security.md"
    fi
    ;;
  "pip3 install "*)
    after="${norm#pip3 install }"
    has_positional=0
    for w in $after; do
      case "$w" in
        -*) ;;
        *)  has_positional=1; break ;;
      esac
    done
    if [ "$has_positional" -eq 1 ]; then
      reject "pip3 install <pkg> bypasses requirements.txt review. edit requirements.txt, then 'pip install --require-hashes -r requirements.txt'. see .claude/rules/security.md"
    fi
    ;;
  "go get "*)    reject "go get <pkg> bypasses go.mod review. edit go.mod, then 'go mod tidy'. see .claude/rules/security.md" ;;
  "deno add "*)  reject "deno add <pkg> bypasses deno.json review (postinstall risk for npm: deps). edit deno.json imports by hand, then 'deno install' to refresh the lockfile. see .claude/rules/security-supply-chain.md" ;;
esac

exit 0
