#!/usr/bin/env bash

download_verified() {
  url="$1"
  expected="$2"
  destination="$3"

  case "$expected" in
    [0-9a-f][0-9a-f]*) ;;
    *) echo "invalid sha256 for $url" >&2; return 1 ;;
  esac
  if [ "${#expected}" -ne 64 ]; then
    echo "invalid sha256 length for $url" >&2
    return 1
  fi

  temporary="${destination}.download"
  rm -f "$temporary"
  if command -v curl >/dev/null 2>&1; then
    if ! curl -fsSL "$url" -o "$temporary"; then
      rm -f "$temporary"
      return 1
    fi
  elif command -v wget >/dev/null 2>&1; then
    if ! wget -q "$url" -O "$temporary"; then
      rm -f "$temporary"
      return 1
    fi
  else
    echo "need curl or wget on PATH" >&2
    return 1
  fi

  if command -v sha256sum >/dev/null 2>&1; then
    actual=$(sha256sum "$temporary" | awk '{print $1}')
  elif command -v shasum >/dev/null 2>&1; then
    actual=$(shasum -a 256 "$temporary" | awk '{print $1}')
  else
    echo "need sha256sum or shasum on PATH" >&2
    rm -f "$temporary"
    return 1
  fi

  if [ "$actual" != "$expected" ]; then
    echo "sha256 mismatch for $url" >&2
    echo "expected: $expected" >&2
    echo "actual:   $actual" >&2
    rm -f "$temporary"
    return 1
  fi

  mv "$temporary" "$destination"
}
