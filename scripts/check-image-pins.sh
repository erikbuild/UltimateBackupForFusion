#!/usr/bin/env bash
# check-image-pins: enforce that every container image reference is pinned
# to an immutable digest, not a mutable tag.
#
# why: tj-actions (CVE-2025-30066) rewrote historical version tags to point
# at malicious commits. only repos pinned to commit SHAs were untouched.
# the same attack class applies to docker tags. an `image: redis:7` reference
# can point at a different binary tomorrow than today; `image: redis:7@sha256:...`
# cannot.
#
# scans:
#   - **/Dockerfile, **/Dockerfile.*, **/*.dockerfile
#   - docker-compose*.yml, docker-compose*.yaml
#   - docker/**/*.yml, docker/**/*.yaml
#   - .gitlab-ci.yml, **/.gitlab-ci*.yml (image: directives in CI jobs are
#     subject to the same mutable-tag problem)
#   - kustomize/**/*.yaml, helm/**/values*.yaml (best-effort)
#
# rule: every `FROM <image>` and `image: <image>` must include `@sha256:<hex>`.
# exceptions:
#   - `FROM scratch` (no upstream image)
#   - `FROM --platform=...` is parsed correctly (the image follows)
#   - lines containing `# pin-exempt:` (with a stated reason) are skipped
#
# exit:
#   0 - no unpinned images
#   1 - at least one unpinned image (or other check failure)
#
# usage:
#   bash scripts/check-image-pins.sh [path...]
# default path: current directory. a directory is read through scripts/lib/project_files.py:
# inside a git work tree only that repository's own files are scanned, and gitignored files
# are not. a file named outright is scanned whatever git makes of it.
#
# this script does not need network access. it only reads files.

set -uo pipefail

RED='\033[0;31m'
YELLOW='\033[0;33m'
GREEN='\033[0;32m'
NC='\033[0m'

# tty detection - colour only when stdout is a terminal
if [ ! -t 1 ]; then
  RED=''; YELLOW=''; GREEN=''; NC=''
fi

ROOTS=("$@")
if [ "${#ROOTS[@]}" -eq 0 ]; then
  ROOTS=(".")
fi

PROJECT_FILES="$(dirname "$0")/lib/project_files.py"

# image_file_name <name> - true when a file of that name carries image references
image_file_name() {
  case "$1" in
    Dockerfile|Dockerfile.*|*.dockerfile) return 0 ;;
    docker-compose*.yml|docker-compose*.yaml|compose*.yml|compose*.yaml) return 0 ;;
    *.compose.yml|*.compose.yaml|.gitlab-ci.yml|.gitlab-ci.*.yml) return 0 ;;
  esac
  return 1
}

# image_bearing <path relative to its root> - true when the scan covers the file
image_bearing() {
  # .devcache is the compose bind-mount go module/build cache - third-party sources
  # vendor their own compose files there; they are not this project's images.
  case "/$1" in
    */.devcache/*) return 1 ;;
  esac
  # also docker/**/*.yml, kustomize/**/*.yaml, helm/**/*.yaml when present.
  case "$1" in
    docker/*.yml|docker/*.yaml|kustomize/*.yml|kustomize/*.yaml|helm/*.yml|helm/*.yaml) return 0 ;;
  esac
  case "/$1" in
    */node_modules/*|*/.claude/worktrees/*) return 1 ;;
  esac
  image_file_name "${1##*/}"
}

# collect candidate files from the project's own files. gitignored content is not among
# them: an upstream clone or a cache vendors its own images, and they are not this project's.
# a list that cannot be produced fails the scan, because nothing was scanned
files=()
for root in "${ROOTS[@]}"; do
  if [ ! -e "$root" ]; then
    printf '%bWARNING:%b path not found: %s\n' "$YELLOW" "$NC" "$root" >&2
    continue
  fi
  if [ -f "$root" ]; then
    # a file named outright is scanned whatever git makes of it
    if image_file_name "${root##*/}"; then
      files+=("$root")
    fi
    continue
  fi
  if ! listing=$(python3 "$PROJECT_FILES" "$root"); then
    printf '%bcheck-image-pins: FAIL%b - cannot list the project files under %s with %s\n' "$RED" "$NC" "$root" "$PROJECT_FILES" >&2
    exit 1
  fi
  while IFS= read -r rel; do
    if [ -n "$rel" ] && image_bearing "$rel"; then
      files+=("$root/$rel")
    fi
  done <<EOF
$listing
EOF
done

if [ "${#files[@]}" -eq 0 ]; then
  printf '%bok:%b no image-bearing files found\n' "$GREEN" "$NC"
  exit 0
fi

# de-dupe without mapfile, which stock macos bash 3.2 does not provide.
sorted_files=$(printf '%s\n' "${files[@]}" | sort -u)
files=()
while IFS= read -r f; do
  [ -n "$f" ] && files+=("$f")
done <<EOF
$sorted_files
EOF

ERRORS=0
SCANNED=0

is_digest_pinned() {
  # arg: an image reference e.g. "node:20", "redis:7-alpine@sha256:abc..."
  # return 0 if pinned (contains @sha256:), 1 otherwise
  case "$1" in
    *"@sha256:"*) return 0 ;;
    scratch)      return 0 ;;  # no image to pin
    *) return 1 ;;
  esac
}

scan_dockerfile() {
  local f="$1" lineno=0 line image alias aliases=" "
  while IFS= read -r line || [ -n "$line" ]; do
    lineno=$((lineno + 1))
    # skip comments, blanks, pin-exempt lines
    case "$line" in
      \#*|""|*"# pin-exempt:"*) continue ;;
    esac
    # match FROM (case-insensitive); strip optional --platform=... arg and "AS <name>"
    if [[ "$line" =~ ^[[:space:]]*[Ff][Rr][Oo][Mm][[:space:]]+(--platform=[^[:space:]]+[[:space:]]+)?([^[:space:]]+) ]]; then
      image="${BASH_REMATCH[2]}"
      case "$aliases" in
        *" $image "*) ;;
        *)
          if ! is_digest_pinned "$image"; then
            printf '%bunpinned:%b %s:%d  FROM %s\n' "$RED" "$NC" "$f" "$lineno" "$image"
            ERRORS=$((ERRORS + 1))
          fi
          ;;
      esac
      if [[ "$line" =~ [[:space:]][Aa][Ss][[:space:]]+([A-Za-z0-9_.-]+)[[:space:]]*$ ]]; then
        alias="${BASH_REMATCH[1]}"
        aliases="${aliases}${alias} "
      fi
    fi
  done < "$f"
}

scan_compose_or_yaml() {
  local f="$1" lineno=0 line image
  while IFS= read -r line || [ -n "$line" ]; do
    lineno=$((lineno + 1))
    case "$line" in
      \#*|""|*"# pin-exempt:"*) continue ;;
    esac
    # match  image: foo:bar  or  image: "foo:bar"  or  image: 'foo:bar'
    if [[ "$line" =~ ^[[:space:]]*image:[[:space:]]*[\"\']?([^\"\'#[:space:]]+) ]]; then
      image="${BASH_REMATCH[1]}"
      # skip env-var only (e.g. image: ${SOMETHING}) - can't statically check
      case "$image" in
        '${'*) continue ;;
      esac
      if ! is_digest_pinned "$image"; then
        printf '%bunpinned:%b %s:%d  image: %s\n' "$RED" "$NC" "$f" "$lineno" "$image"
        ERRORS=$((ERRORS + 1))
      fi
    fi
  done < "$f"
}

for f in "${files[@]}"; do
  # a file that cannot be read was not scanned, and an unscanned file is not a pinned one
  if [ ! -r "$f" ]; then
    printf '%bcheck-image-pins: FAIL%b - cannot read %s, so its images were not checked\n' "$RED" "$NC" "$f" >&2
    exit 1
  fi
  SCANNED=$((SCANNED + 1))
  case "$(basename "$f")" in
    Dockerfile|Dockerfile.*|*.dockerfile)
      scan_dockerfile "$f"
      ;;
    *)
      scan_compose_or_yaml "$f"
      ;;
  esac
done

echo ""
if [ "$ERRORS" -gt 0 ]; then
  printf '%bcheck-image-pins: FAIL%b - %d unpinned image(s) in %d file(s)\n' "$RED" "$NC" "$ERRORS" "$SCANNED" >&2
  echo "  fix: replace 'image: foo:1.2.3' with 'image: foo:1.2.3@sha256:<digest>'" >&2
  echo "  to find the digest: docker pull foo:1.2.3 && docker inspect foo:1.2.3 --format '{{index .RepoDigests 0}}'" >&2
  echo "  renovate updates digests automatically once they are present (matchUpdateTypes: digest)" >&2
  exit 1
fi

printf '%bcheck-image-pins: PASS%b - all images in %d file(s) are digest-pinned (or pin-exempt)\n' "$GREEN" "$NC" "$SCANNED"
exit 0
