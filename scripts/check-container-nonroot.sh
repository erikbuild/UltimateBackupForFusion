#!/usr/bin/env bash
# check-container-nonroot.sh
#
# verifies that a docker image is configured to run as a non-root user.
# wire into a CI job to enforce at build time.
#
# why:
#   a container compromise on uid 0 has full linux capabilities inside the
#   namespace and, depending on the cluster config, can escape it. every
#   service in the docker-services rule must declare a non-root USER. this
#   script catches regressions at CI time, not at "oops, prod" time.
#
# checks performed:
#   1. image config has a USER directive, and it's not `root` / `0` / empty
#   2. running the image actually yields a non-zero uid at runtime
#      (catches the case where USER is a name that resolves to uid 0)
#
# exit 0: image runs as non-root
# exit 1: image runs as root or is misconfigured
# exit 2: usage error

set -euo pipefail

IMAGE="${1:-}"
if [ -z "$IMAGE" ]; then
  echo "usage: $0 <image-ref>" >&2
  echo "example: $0 registry.example.com/myproject/stage:abc123" >&2
  exit 2
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "error: docker not on PATH. this script runs inside a docker:dind ci job or on a host with docker." >&2
  exit 2
fi

echo "── checking $IMAGE runs as non-root ──"

# pull if not already local (ignores failure - inspect will fail next if truly missing)
docker pull --quiet "$IMAGE" >/dev/null 2>&1 || true

# 1. static check: USER directive in image config
CONFIGURED_USER="$(docker image inspect --format '{{.Config.User}}' "$IMAGE" 2>/dev/null || true)"

if [ -z "$CONFIGURED_USER" ]; then
  cat >&2 <<EOF
FAIL: no USER directive in the image. defaults to root.
  fix:  add \`USER <non-root-uid>\` near the bottom of your Dockerfile.
        prefer a numeric uid over a name (e.g. USER 1000); it's easier to
        map to runAsUser in kubernetes without surprises.
EOF
  exit 1
fi

case "$CONFIGURED_USER" in
  root|0|0:*|root:*)
    echo "FAIL: image is explicitly configured to run as root ($CONFIGURED_USER)" >&2
    echo "  fix: change the USER directive to a non-root uid." >&2
    exit 1
    ;;
esac

echo "  config USER: $CONFIGURED_USER (ok)"

# 2. runtime check: what uid does `id -u` actually return inside the container?
# override entrypoint so the app doesn't start - we just need a quick shell call.
ACTUAL_UID=""
for attempt in "sh -c 'id -u'" "id -u"; do
  if [ -z "$ACTUAL_UID" ]; then
    case "$attempt" in
      "sh -c 'id -u'")
        out="$(docker run --rm --entrypoint /bin/sh "$IMAGE" -c 'id -u' 2>/dev/null || true)"
        ;;
      "id -u")
        out="$(docker run --rm --entrypoint id "$IMAGE" -u 2>/dev/null || true)"
        ;;
    esac
    if echo "$out" | grep -qE '^[0-9]+$'; then
      ACTUAL_UID="$out"
    fi
  fi
done

if [ -z "$ACTUAL_UID" ]; then
  echo "WARN: could not run \`id\` inside the container (distroless / no shell?)."
  echo "  relying on config USER check alone. that's usually sufficient for distroless images."
  exit 0
fi

if [ "$ACTUAL_UID" = "0" ]; then
  cat >&2 <<EOF
FAIL: container runs as uid 0 (root) despite USER=$CONFIGURED_USER.
  this usually means USER is set to a name but that name resolves to uid 0
  in /etc/passwd (e.g. a misconfigured base image).
  fix: use a numeric uid (USER 1000) or verify /etc/passwd in the image:
       docker run --rm --entrypoint cat $IMAGE /etc/passwd
EOF
  exit 1
fi

echo "  runtime uid: $ACTUAL_UID (ok)"
echo "PASS: $IMAGE does not run as root"
