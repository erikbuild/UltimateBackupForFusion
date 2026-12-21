#!/usr/bin/env bash
# ConfigChange hook - non-blocking audit log of edits to claude code config
# during a session.
#
# input: json on stdin with fields: source, file_path, cwd, session_id.
# source values: user_settings | project_settings | local_settings |
#                policy_settings | skills
#
# writes one timestamped jsonl line to .claude/config-audit.log per event.
# never blocks (always exits 0) - this is a trail, not a gate.

set -euo pipefail

INPUT="$(cat)"

if [ -z "${CLAUDE_PROJECT_DIR:-}" ]; then
  CLAUDE_PROJECT_DIR="$(pwd)"
fi

LOG="$CLAUDE_PROJECT_DIR/.claude/config-audit.log"
TS="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

if command -v jq >/dev/null 2>&1; then
  LINE="$(printf '%s' "$INPUT" | jq -c --arg ts "$TS" '{
    ts: $ts,
    source: (.source // "unknown"),
    file: (.file_path // ""),
    session: (.session_id // "")
  }')"
else
  # portable fallback: scrape three fields from the raw json. a missing field
  # is normal (not every event carries every key), so swallow grep's no-match
  # exit code - this hook must never fail and never block.
  flat="$(printf '%s' "$INPUT" | tr '\n' ' ')"
  src="$(printf '%s' "$flat" | grep -oE '"source"[[:space:]]*:[[:space:]]*"[^"]*"' | head -1 | awk -F'"' '{print $(NF-1)}' || true)"
  fp="$(printf '%s' "$flat" | grep -oE '"file_path"[[:space:]]*:[[:space:]]*"[^"]*"' | head -1 | awk -F'"' '{print $(NF-1)}' || true)"
  sid="$(printf '%s' "$flat" | grep -oE '"session_id"[[:space:]]*:[[:space:]]*"[^"]*"' | head -1 | awk -F'"' '{print $(NF-1)}' || true)"
  # escape backslashes first, then double-quotes, so the json stays valid
  src="${src//\\/\\\\}"; src="${src//\"/\\\"}"
  fp="${fp//\\/\\\\}";   fp="${fp//\"/\\\"}"
  sid="${sid//\\/\\\\}"; sid="${sid//\"/\\\"}"
  LINE="{\"ts\":\"$TS\",\"source\":\"${src:-unknown}\",\"file\":\"${fp:-}\",\"session\":\"${sid:-}\"}"
fi

printf '%s\n' "$LINE" >> "$LOG"
exit 0
