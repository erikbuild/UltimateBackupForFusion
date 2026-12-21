#!/usr/bin/env bash
set -euo pipefail

target=$(git rev-parse --git-path hooks)/pre-push
[ -f "$target" ] || exit 0
sha=$(shasum -a 256 "$target" | awk '{print $1}')
if [ "$sha" = 65ae3acbb2a73e98c5df313fe00464abd5565ec1dabe55fde649af3ce28d4d63 ]; then
  rm -f "$target"
  echo "removed prior toolkit pre-push; enable it after make prepush-ready"
fi
