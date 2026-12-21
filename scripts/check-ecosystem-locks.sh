#!/usr/bin/env bash
set -euo pipefail

while IFS= read -r -d '' manifest; do
  dir=$(dirname "$manifest")
  command -v go >/dev/null 2>&1 || { echo "FAIL: go is required to verify $manifest" >&2; exit 1; }
  if ! diff_output=$(cd "$dir" && go mod tidy -diff 2>/dev/null); then
    echo "FAIL: $manifest could not be synchronized with go mod tidy -diff" >&2
    exit 1
  fi
  if [ -n "$diff_output" ]; then
    echo "FAIL: $manifest is out of sync. run: cd $dir && go mod tidy" >&2
    exit 1
  fi
  lock="$dir/go.sum"
  [ "$dir" = "." ] && lock=go.sum
  if [ -f "$lock" ] && ! git ls-files --error-unmatch "$lock" >/dev/null 2>&1; then
    echo "FAIL: $lock exists but is not tracked" >&2
    exit 1
  fi
done < <(git ls-files -z 'go.mod' '*/go.mod')

cargo_roots=""
while IFS= read -r -d '' manifest; do
  command -v cargo >/dev/null 2>&1 || { echo "FAIL: cargo is required to verify $manifest" >&2; exit 1; }
  root_manifest=$(cargo locate-project --workspace --message-format plain --manifest-path "$manifest" 2>/dev/null) || {
    echo "FAIL: cannot resolve Cargo workspace for $manifest" >&2
    exit 1
  }
  case "|$cargo_roots|" in *"|$root_manifest|"*) continue ;; esac
  cargo_roots="$cargo_roots|$root_manifest"
  dir=$(dirname "$root_manifest")
  lock="$dir/Cargo.lock"
  [ "$dir" = "." ] && lock=Cargo.lock
  git ls-files --error-unmatch "$lock" >/dev/null 2>&1 || { echo "FAIL: $root_manifest requires tracked $lock" >&2; exit 1; }
  if ! cargo metadata --locked --no-deps --format-version 1 --manifest-path "$root_manifest" >/dev/null; then
    echo "FAIL: $lock is out of sync. run: cd $dir && cargo generate-lockfile" >&2
    exit 1
  fi
done < <(git ls-files -z 'Cargo.toml' '*/Cargo.toml')

echo 'Go and Cargo lockfiles are tracked and synchronized'
