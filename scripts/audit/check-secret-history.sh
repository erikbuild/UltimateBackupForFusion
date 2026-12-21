#!/usr/bin/env bash
# check-secret-history.sh
#
# scans committed git history for high-signal secret patterns. this is the
# no-dependency backstop: `gitleaks git` (the secrets-gitleaks run_command) is
# more thorough, but requires the tool to be installed. this script needs only
# git + grep, so it runs anywhere CI or a fresh clone lands.
#
# a match here means a secret was committed at some point, even if a later
# commit removed it - the blob still lives in history and must be rotated and
# purged (git filter-repo), not just deleted in a new commit.
#
# exit 0: no secrets found in history
# exit 1: a secret pattern matched a historical blob
# exit 2: not a git repo, git unavailable, or git could not read part of history
set -euo pipefail

# git's diagnostics are classified below by their english prefixes, so every
# tool runs untranslated. the c locale also keeps [A-Z] in grep and sed to ascii
export LC_ALL=C

if ! command -v git >/dev/null 2>&1; then
  echo "error: git not on PATH" >&2
  exit 2
fi
if ! git rev-parse --git-dir >/dev/null 2>&1; then
  echo "error: not inside a git repository" >&2
  exit 2
fi

# the patterns live in scripts/lib/secret-patterns.txt, next to this script's
# directory and shared with pre-commit and pre-push. a list that cannot be read
# exits 2: nothing was scanned
lib_dir="$(dirname "$0")/../lib"
if ! . "$lib_dir/secret-patterns.sh" 2>/dev/null || ! PATTERNS="$(secret_patterns "$lib_dir/secret-patterns.txt")"; then
  echo "error: cannot read the secret-pattern list $lib_dir/secret-patterns.txt" >&2
  exit 2
fi

# build one alternation for a single pass over history.
alt="$(printf '%s' "$PATTERNS" | paste -sd '|' -)"

echo "── scanning full git history for committed secrets ──"

# git grep across every commit reachable from all refs. -I skips binary blobs.
# -e binds the pattern explicitly: the alternation currently starts with AKIA,
# but a future pattern starting with a dash must not become grep options.
# revs are piped through xargs, never expanded onto one command line: a large
# history overflows ARG_MAX and the exec failure would read as "no secrets found"
# two synthetic aws key ids that the toolkit's own regression tests use as
# fixtures are exempt at any path: AKIA + sixteen A, and AKIA +
# 1234567890ABCDEF. an exempt value is masked only where it stands as a whole
# key id, with no key id character on either side. each pass masks every value
# it can; two values sharing one separator need a second pass, so the loop
# repeats until none is left. only the aws pattern is checked on the masked
# line; every other pattern is checked on the raw line, so a fixture can never
# hide a secret of another kind that contains it. masking runs as its own step
# so a sed error stops the scan instead of emptying the hit list, and each
# rescan tolerates only grep's no-match exit
aws_key='AKIA[0-9A-Z]{16}'
other_alt="$(printf '%s\n' "$PATTERNS" | grep -vxF -e "$aws_key" | paste -sd '|' -)"
# a scan that could not read all of history exits 2 instead of reporting
# clean. exit codes alone cannot show it: git grep reports an unreadable blob
# with exit 1, the same as no match, and bsd xargs reports a child killed by a
# signal as 1 too. so:
# - rev-list --objects walks every reachable object and must exit 0, which
#   catches a missing commit, tree or blob without relying on stderr
# - rev-list and xargs must exit 0, and each git grep run notes its own exit
#   above 1, so xargs exits 0 whenever every run behaved
# - every step's stderr goes to one file, proven writable first. git's
#   warnings, hints and GIT_TRACE lines there are passed on; any other line
#   means a step failed
# an empty history skips xargs, which gnu and busybox would otherwise run once
# with no revs
if ! git_errors="$(mktemp)"; then
  echo "error: could not create a file for git's diagnostics, so the scan is incomplete" >&2
  exit 2
fi
trap 'rm -f "$git_errors"' EXIT
scan_incomplete() {
  echo "error: git could not read part of history, so the scan is incomplete:" >&2
  if [ -s "$git_errors" ]; then
    sed 's/^/  /' "$git_errors" >&2
  fi
  if [ -n "${1:-}" ]; then
    echo "  $1" >&2
  fi
  exit 2
}
printf 'probe\n' >"$git_errors" 2>/dev/null || true
[ -s "$git_errors" ] || scan_incomplete "cannot write the diagnostic file $git_errors"
: >"$git_errors"
git rev-list --objects --all >/dev/null 2>>"$git_errors" || scan_incomplete "git rev-list --objects exited $?"
revs="$(git rev-list --all 2>>"$git_errors")" || scan_incomplete "git rev-list exited $?"
raw=""
if [ -n "$revs" ]; then
  grep_revs='alt=$1; shift; git grep -I -n -E -e "$alt" "$@"; rc=$?; if [ "$rc" -gt 1 ]; then echo "git grep exited $rc" >&2; fi'
  raw="$(printf '%s\n' "$revs" | xargs sh -c "$grep_revs" sh "$alt" 2>>"$git_errors")" || scan_incomplete "xargs exited $?"
fi
rc=0
failures="$(grep -vE '^(warning|hint): |^[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]+ ' "$git_errors")" || rc=$?
if [ "$rc" -gt 1 ]; then
  scan_incomplete "could not read the diagnostic file $git_errors"
fi
if [ -n "$failures" ]; then
  scan_incomplete
fi
if [ -s "$git_errors" ]; then
  cat "$git_errors" >&2
fi
masked="$(printf '%s\n' "$raw" | sed -E \
  -e ':mask' \
  -e 's/(^|[^0-9A-Z])AKIA(A{16}|1234567890ABCDEF)([^0-9A-Z]|$)/\1<fixture>\3/g' \
  -e 'tmask')"
aws_hits="$(printf '%s\n' "$masked" | grep -E -e "$aws_key")" || [ $? -eq 1 ]
other_hits="$(printf '%s\n' "$raw" | grep -E -e "$other_alt")" || [ $? -eq 1 ]
hits="$(printf '%s\n' "$aws_hits" "$other_hits" | sed '/^$/d')"

if [ -n "$hits" ]; then
  echo "FAIL: secret patterns found in git history:" >&2
  # collapse to <commit>:<file> - don't reprint the secret value itself.
  printf '%s\n' "$hits" | awk -F: '{print "  " $1 ":" $2}' | sort -u | head -50 >&2
  cat >&2 <<'EOF'

these blobs live in history even if a newer commit removed them.
fix:
  1. rotate the exposed credential now - assume it is compromised
  2. purge it from history: git filter-repo --replace-text <patterns>
  3. force-push the rewritten history (coordinate with the team first)
EOF
  exit 1
fi

echo "no secrets found in git history"
