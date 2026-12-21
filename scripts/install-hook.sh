#!/usr/bin/env bash
set -euo pipefail

hook="${1:-}"
case "$hook" in pre-commit|commit-msg|pre-push) ;; *) echo 'usage: scripts/install-hook.sh <pre-commit|commit-msg|pre-push>' >&2; exit 2 ;; esac
source_file="scripts/$hook"
hook_dir=$(git rev-parse --git-path hooks)
target_file="$hook_dir/$hook"
marker="# erikbuild-toolkit-hook: $hook"
case "$hook" in
  pre-commit) prior_sha=f030cc969e78ed11776f61db2d651c89426af6b8f6e46e2d10a1bf4fb16789b1 ;;
  commit-msg) prior_sha=e993301bb7ef52bb8877c248ab6535ad9fb7e060875f38ca906076b6bab0866e ;;
  pre-push) prior_sha=65ae3acbb2a73e98c5df313fe00464abd5565ec1dabe55fde649af3ce28d4d63 ;;
esac

mkdir -p "$hook_dir"
if [ -e "$target_file" ] && ! cmp -s "$source_file" "$target_file"; then
  installed_sha=$(shasum -a 256 "$target_file" | awk '{print $1}')
  if ! grep -qF "$marker" "$target_file" && [ "$installed_sha" != "$prior_sha" ]; then
    echo "refusing to overwrite existing $target_file" >&2
    echo "compose scripts/$hook with the repository's hook manager, then retry" >&2
    exit 1
  fi
fi
cp "$source_file" "$target_file"
chmod +x "$target_file"
echo "installed $target_file"
