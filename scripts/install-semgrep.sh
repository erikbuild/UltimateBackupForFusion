#!/usr/bin/env bash
# Pulls the repository-pinned multi-architecture Semgrep container image.
set -euo pipefail

IMAGE='semgrep/semgrep:1.174.0@sha256:f1f7b71861c7b28b6e0f661225a2c4f58a484f5d0f182465c6d6b3b22f972ade'
if ! command -v docker >/dev/null 2>&1; then
  echo 'docker is required for the pinned Semgrep container' >&2
  exit 1
fi
docker pull "$IMAGE"
docker run --rm "$IMAGE" semgrep --version
printf 'run with: docker run --rm -v "$PWD:/src" -w /src %s semgrep <args>\n' "$IMAGE"
