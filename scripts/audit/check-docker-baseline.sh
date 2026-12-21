#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
cd "$ROOT"

# compose entrypoints among the project's own files. gitignored content is not among them:
# a compose file inside an upstream clone or a cache is not this project's service. a list
# that cannot be produced fails the audit, because nothing was audited
PROJECT_FILES="$ROOT/scripts/lib/project_files.py"
if ! project_files=$(python3 "$PROJECT_FILES" .); then
  echo "FAIL: cannot list the project files with $PROJECT_FILES" >&2
  exit 1
fi
compose_files=""
while IFS= read -r file; do
  case "$file" in
    node_modules/*|.claude/worktrees/*) continue ;;
    docker/*.yml|docker/*.yaml) ;;
    *)
      case "${file##*/}" in
        docker-compose*.yml|docker-compose*.yaml|compose*.yml|compose*.yaml|*.compose.yml|*.compose.yaml) ;;
        *) continue ;;
      esac
      ;;
  esac
  compose_files="$compose_files./$file
"
done <<EOF
$project_files
EOF
compose_files=$(printf '%s' "$compose_files" | sort -u)
if [ -z "$compose_files" ]; then
  echo 'no compose files found (ok)'
  exit 0
fi
if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
  echo 'FAIL: Docker Compose is required to validate the merged service configuration' >&2
  exit 1
fi

issues=0
while IFS= read -r compose_file; do
  [ -n "$compose_file" ] || continue
  set -- -f "$compose_file"
  case "$compose_file" in
    *.local.yml) base_file=${compose_file%.local.yml}.yml ;;
    *.dev.yml) base_file=${compose_file%.dev.yml}.yml ;;
    *.override.yml) base_file=${compose_file%.override.yml}.yml ;;
    *.local.yaml) base_file=${compose_file%.local.yaml}.yaml ;;
    *.dev.yaml) base_file=${compose_file%.dev.yaml}.yaml ;;
    *.override.yaml) base_file=${compose_file%.override.yaml}.yaml ;;
    *) base_file="" ;;
  esac
  if [ -n "$base_file" ] && grep -q '^include:' "$compose_file"; then
    # A local composition using Compose `include` is a complete entrypoint,
    # not an override fragment. Layering its base again duplicates services.
    base_file=""
  fi
  if [ -n "$base_file" ]; then
      # the base is merged in, so it has to be one of the project's compose files too
      if ! grep -qxF -- "$base_file" <<EOF
$compose_files
EOF
      then
        echo "FAIL: override $compose_file has no base entrypoint $base_file among the project's files" >&2
        if [ -e "$base_file" ]; then
          echo "  $base_file is on disk, but gitignored or part of another repository" >&2
        fi
        issues=$((issues + 1))
        continue
      fi
      set -- -f "$base_file" -f "$compose_file"
  fi
  temporary=$(mktemp)
  if ! docker compose "$@" config --no-interpolate --format json >"$temporary"; then
    echo "FAIL: Docker Compose could not normalize $compose_file" >&2
    issues=$((issues + 1))
  elif ! python3 "$ROOT/scripts/lib/check_compose_baseline.py" <"$temporary"; then
    echo "  entrypoint: $compose_file" >&2
    issues=$((issues + 1))
  fi
  rm -f "$temporary"
done <<EOF
$compose_files
EOF

[ "$issues" -eq 0 ] || exit 1
