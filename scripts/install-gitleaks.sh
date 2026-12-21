#!/usr/bin/env bash
# Installs a repository-pinned Gitleaks release after SHA-256 verification.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
. "$ROOT/scripts/lib/download-verified.sh"
VERSION=8.30.1
OS=$(uname -s)
ARCH=$(uname -m)

case "$OS/$ARCH" in
  Darwin/arm64) slug=darwin_arm64; sha=b40ab0ae55c505963e365f271a8d3846efbc170aa17f2607f13df610a9aeb6a5 ;;
  Darwin/x86_64) slug=darwin_x64; sha=dfe101a4db2255fc85120ac7f3d25e4342c3c20cf749f2c20a18081af1952709 ;;
  Linux/aarch64|Linux/arm64) slug=linux_arm64; sha=e4a487ee7ccd7d3a7f7ec08657610aa3606637dab924210b3aee62570fb4b080 ;;
  Linux/x86_64|Linux/amd64) slug=linux_x64; sha=551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb ;;
  MINGW*/x86_64|MSYS*/x86_64|CYGWIN*/x86_64) slug=windows_x64; sha=d29144deff3a68aa93ced33dddf84b7fdc26070add4aa0f4513094c8332afc4e ;;
  *) echo "unsupported platform: $OS/$ARCH" >&2; exit 1 ;;
esac

case "$slug" in windows_*) ext=zip; binary=gitleaks.exe ;; *) ext=tar.gz; binary=gitleaks ;; esac
asset="gitleaks_${VERSION}_${slug}.${ext}"
url="https://github.com/gitleaks/gitleaks/releases/download/v${VERSION}/${asset}"
install_dir="${GITLEAKS_INSTALL_DIR:-$HOME/.local/bin}"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
download_verified "$url" "$sha" "$tmp/$asset"
case "$ext" in zip) unzip -q "$tmp/$asset" -d "$tmp" ;; *) tar -xzf "$tmp/$asset" -C "$tmp" ;; esac
mkdir -p "$install_dir"
install -m 0755 "$tmp/$binary" "$install_dir/$binary"
"$install_dir/$binary" version
