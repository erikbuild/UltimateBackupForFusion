#!/usr/bin/env bash
# verifies .gitignore contains required safety patterns.
#
# reads patterns from .erikbuild/required-gitignore.txt if it exists
# (shipped with the kit). falls back to a minimal universal set if the
# file doesn't exist.
set -euo pipefail

if [ ! -f .gitignore ]; then
  echo "FAIL: no .gitignore file"
  echo "fix: seed .gitignore from .erikbuild/required-gitignore.txt"
  exit 1
fi

# read required patterns from the shipped list, or use fallback.
# while-read instead of mapfile: stock macos ships bash 3.2, which has no mapfile
if [ -f .erikbuild/required-gitignore.txt ]; then
  PATTERNS=()
  while IFS= read -r line || [ -n "$line" ]; do
    PATTERNS+=("$line")
  done < .erikbuild/required-gitignore.txt
else
  # universal minimum - only patterns that apply to every project
  PATTERNS=(".env" "*.pem" "*.key" "credentials.json")
fi

missing=0
for pat in "${PATTERNS[@]}"; do
  # strip a trailing CR: on windows, git autocrlf or an editor can rewrite
  # .erikbuild/required-gitignore.txt to CRLF, and the read loop keeps the \r -
  # without this every grep below misses and the check fails on all patterns
  pat="${pat%$'\r'}"
  # skip empty lines and comments
  [[ -z "$pat" || "$pat" == \#* || "$pat" == \!* ]] && continue
  if ! grep -qFx "$pat" .gitignore 2>/dev/null; then
    echo "FAIL: .gitignore missing pattern: $pat"
    missing=$((missing + 1))
  fi
done

if [ "$missing" -gt 0 ]; then
  echo ""
  echo "$missing patterns missing. fix: append them to .gitignore (source list: .erikbuild/required-gitignore.txt)"
fi

# kit-payload paths must NOT be ignored. copier update sees the project
# through a git clone, so a kit file that gitignore hides from git looks
# user-deleted and is stripped on the next update, leaving the kit silently
# half-installed. probes are pathnames, one per kit payload root, so the
# check still fires after the files are gone. --no-index also flags
# tracked-but-ignored files: those survive one update, but every kit file a
# later version adds lands untracked-ignored and is stripped
KIT_PATHS=(
  ".claude/CLAUDE.md"
  ".claude/settings.json"
  ".claude/rules/engineering-standards.md"
  ".claude/hooks/require_read_before_edit.py"
  ".claude/commands/preflight.md"
  ".claude/skills/config-and-env/SKILL.md"
  ".erikbuild/required-gitignore.txt"
  "scripts/pre-commit"
  "scripts/audit/check-gitignore-coverage.sh"
  "docs/CHANGELOG.md"
  "docs/decisions/README.md"
  "AGENTS.md"
  "Makefile"
  ".copier-answers.yml"
  ".editorconfig"
  ".gitattributes"
)

rc=0
ignored=$(git check-ignore --no-index -- "${KIT_PATHS[@]}") || rc=$?
if [ "$rc" -gt 1 ]; then
  echo "FAIL: git check-ignore errored (exit $rc) - this check needs to run inside a git repo"
  exit 1
fi

hidden=0
if [ -n "$ignored" ]; then
  # headline says "git ignores", not ".gitignore", because the matching rule
  # can also live in .git/info/exclude or a global excludes file - the
  # matched-by line names the actual source
  while IFS= read -r p; do
    echo "FAIL: git ignores kit file: $p"
    git check-ignore -v --no-index -- "$p" | sed 's/^/  matched by /'
    hidden=$((hidden + 1))
  done <<<"$ignored"
  echo ""
  echo "kit files git cannot see are stripped by the next copier update."
  echo "fix: remove or narrow the matching pattern named above"
  if grep -q "^\.claude/" <<<"$ignored"; then
    echo "ignore .claude/settings.local.json and .claude/config-audit.log, never .claude/ wholesale"
  fi
fi

if [ "$missing" -gt 0 ] || [ "$hidden" -gt 0 ]; then
  exit 1
fi

echo "all required patterns present"
