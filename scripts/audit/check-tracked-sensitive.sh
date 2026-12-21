#!/usr/bin/env bash
# checks for sensitive files tracked by git
set -euo pipefail

hits=""
for pattern in '*.env' '.env' '.env.*' '*.pem' '*.key' '*.p12' '*.pfx' '*.jks' \
               '*.p8' '*.mobileprovision' '*.provisionprofile' \
               '*credentials*.json' '*service-account*.json' '*.map' \
               'id_rsa' 'id_ed25519' 'id_ecdsa'; do
  found="$(git ls-files "$pattern" 2>/dev/null || true)"
  # filter out allowed patterns
  found="$(echo "$found" | grep -vE '\.(example|sample)$' || true)"
  if [ -n "$found" ]; then
    hits="$hits$found"$'\n'
  fi
done

if [ -n "$hits" ]; then
  echo "FAIL: sensitive files tracked in git:"
  echo "$hits" | sed 's/^/  /'
  echo ""
  echo "fix: git rm --cached <file> && add pattern to .gitignore"
  exit 1
fi

echo "no sensitive files tracked"
