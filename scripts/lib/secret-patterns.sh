#!/usr/bin/env bash
# reads scripts/lib/secret-patterns.txt for the bash scanners: scripts/pre-commit, scripts/pre-push
# and scripts/audit/check-secret-history.sh. sourced, never run

# secret_patterns <file> - prints the file's patterns one per line, without # lines, blank lines
# or carriage returns. fails when the file cannot be read or lists no pattern
secret_patterns() {
  local lines
  lines="$(tr -d '\r' <"$1")" || return 1
  lines="$(printf '%s\n' "$lines" | grep -vE '^[[:space:]]*(#|$)')" || return 1
  printf '%s\n' "$lines"
}
