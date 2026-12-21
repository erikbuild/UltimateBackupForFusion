#!/usr/bin/env bash
# Installs a repository-pinned Trivy release after SHA-256 verification.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
. "$ROOT/scripts/lib/download-verified.sh"
VERSION=0.76.1
OS=$(uname -s)
ARCH=$(uname -m)

case "$OS/$ARCH" in
  Darwin/x86_64) slug=macOS-64bit; sha=7aa762eacd582052d053b62dcf972a1ab058abe39a57ccae234ed8894945b6b7 ;;
  Darwin/arm64) slug=macOS-ARM64; sha=11a9b6cd2752011b54f01ea4bd0dbfa9f0c41dc6538d5a3f9d23955f471bf4e5 ;;
  Linux/x86_64|Linux/amd64) slug=Linux-64bit; sha=c7cbe3137fb8a48a17574bede3dd6beb16742d1e9772929940fc90082c39d9c0 ;;
  Linux/aarch64|Linux/arm64) slug=Linux-ARM64; sha=e174dff2a6dba5e3ae41f8d0537a6324405bd08132497340304c6b20e0f16a1f ;;
  MINGW*/x86_64|MSYS*/x86_64|CYGWIN*/x86_64) slug=windows-64bit; sha=1051f49cb22d5284f43425f72aad9cda63ca12ceb92e7caa06903490c82dc9bf ;;
  *) echo "unsupported platform: $OS/$ARCH" >&2; exit 1 ;;
esac

case "$slug" in windows-*) ext=zip; binary=trivy.exe ;; *) ext=tar.gz; binary=trivy ;; esac
asset="trivy_${VERSION}_${slug}.${ext}"
url="https://github.com/aquasecurity/trivy/releases/download/v${VERSION}/${asset}"
install_dir="${TRIVY_INSTALL_DIR:-$HOME/.local/bin}"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
download_verified "$url" "$sha" "$tmp/$asset"
case "$ext" in zip) unzip -q "$tmp/$asset" -d "$tmp" ;; *) tar -xzf "$tmp/$asset" -C "$tmp" ;; esac
mkdir -p "$install_dir"
install -m 0755 "$tmp/$binary" "$install_dir/$binary"
"$install_dir/$binary" --version
