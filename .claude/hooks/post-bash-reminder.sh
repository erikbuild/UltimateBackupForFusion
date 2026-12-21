#!/usr/bin/env bash
# posttooluse hook for Bash. non-blocking. used for gentle reminders.
#
# input: json on stdin
#   { "tool_name": "Bash", "tool_input": { "command": "..." }, "tool_response": {...} }
#
# stderr is shown to claude (and visible to the user). exit 0 always.

set -euo pipefail

INPUT="$(cat)"

if command -v jq >/dev/null 2>&1; then
  CMD="$(printf '%s' "$INPUT" | jq -r '.tool_input.command // empty')"
else
  CMD="$(printf '%s' "$INPUT" \
    | tr '\n' ' ' \
    | grep -oE '"command"[[:space:]]*:[[:space:]]*"[^"]*"' \
    | head -1 \
    | awk -F'"' '{for(i=1;i<=NF;i++) if($i=="command"){print $(i+2);exit}}')"
fi

case "${CMD:-}" in
  *"git add"*)
    echo "reminder: run \`make preflight\` before committing" >&2
    ;;
  *"git commit"*)
    echo "reminder: run the relevant tests for what you changed before pushing" >&2
    ;;
esac

exit 0
