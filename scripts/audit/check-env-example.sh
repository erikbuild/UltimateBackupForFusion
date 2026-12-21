#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
python3 "$ROOT/scripts/lib/check_env_example.py" "$ROOT"
