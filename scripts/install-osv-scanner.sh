#!/usr/bin/env bash
# Installs a repository-pinned OSV-Scanner release after SHA-256 verification.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
. "$ROOT/scripts/lib/download-verified.sh"
VERSION=2.7.0
OS=$(uname -s)
ARCH=$(uname -m)

case "$OS/$ARCH" in
  Darwin/x86_64) asset=osv-scanner_darwin_amd64; sha=e82c5df7ab0a42dff29a1cd0660711447b56b4c0483ff66ad8634df10fd81a45 ;;
  Darwin/arm64) asset=osv-scanner_darwin_arm64; sha=d4926ef8da134332543be276dff157e4c170f99ad91fc48e89448a8816bdf70b ;;
  Linux/x86_64|Linux/amd64) asset=osv-scanner_linux_amd64; sha=160c6253e2922e9e0a6a9771c5c4c40a4b3c6090b34a3cdd5e80c96cc2e4218b ;;
  Linux/aarch64|Linux/arm64) asset=osv-scanner_linux_arm64; sha=4061ef4c021ed3c47f203b818f337e351336cc5cd67c0274fc36bd1dfc728dd7 ;;
  MINGW*/x86_64|MSYS*/x86_64|CYGWIN*/x86_64) asset=osv-scanner_windows_amd64.exe; sha=9964ed64ec9a387391eb4cc006ad5c531154821aef29b793e02c448de4686438 ;;
  *) echo "unsupported platform: $OS/$ARCH" >&2; exit 1 ;;
esac

url="https://github.com/google/osv-scanner/releases/download/v${VERSION}/${asset}"
install_dir="${OSV_INSTALL_DIR:-$HOME/.local/bin}"
binary=osv-scanner
case "$asset" in *.exe) binary=osv-scanner.exe ;; esac
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
download_verified "$url" "$sha" "$tmp/$binary"
mkdir -p "$install_dir"
install -m 0755 "$tmp/$binary" "$install_dir/$binary"
"$install_dir/$binary" --version
