#!/usr/bin/env bash
set -euo pipefail

map_file=$(mktemp)
trap 'rm -f "$map_file"' EXIT
python3 - "$map_file" <<'PY'
import glob
import subprocess
import sys
import ast
import re
from pathlib import Path

manifests = [Path(p) for p in subprocess.check_output(
    ["git", "ls-files", "-z", "pyproject.toml", "*/pyproject.toml"]
).decode().split("\0") if p]
workspace_members: dict[Path, Path] = {}
for manifest in manifests:
    try:
        text = manifest.read_text()
    except OSError as error:
        print(f"FAIL: cannot parse {manifest}: {error}", file=sys.stderr)
        raise SystemExit(1)
    section = re.search(r"(?ms)^\[tool\.uv\.workspace\]\s*(.*?)(?=^\[|\Z)", text)
    def string_array(name: str) -> list[str]:
        if not section:
            return []
        match = re.search(rf"(?ms)^\s*{name}\s*=\s*(\[.*?\])", section.group(1))
        if not match:
            return []
        try:
            values = ast.literal_eval(match.group(1))
        except (SyntaxError, ValueError) as error:
            print(f"FAIL: cannot parse {manifest} {name}: {error}", file=sys.stderr)
            raise SystemExit(1)
        if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
            print(f"FAIL: {manifest} tool.uv.workspace.{name} must be a string list", file=sys.stderr)
            raise SystemExit(1)
        return values
    members = string_array("members")
    excluded: set[Path] = set()
    for pattern in string_array("exclude"):
        excluded.update(Path(item).resolve() for item in glob.glob(str(manifest.parent / pattern)))
    for pattern in members:
        if isinstance(pattern, str):
            for member in glob.glob(str(manifest.parent / pattern)):
                member_path = Path(member).resolve()
                if member_path not in excluded:
                    workspace_members[(member_path / "pyproject.toml").resolve()] = manifest.parent

pairs: set[tuple[str, str]] = set()
for manifest in manifests:
    owner = workspace_members.get(manifest.resolve(), manifest.parent)
    pairs.add((str(manifest), str(owner / "uv.lock")))
with open(sys.argv[1], "wb") as output:
    for manifest, lock in sorted(pairs):
        output.write(manifest.encode() + b"\0" + lock.encode() + b"\0")
PY

found=false
verified=""
while IFS= read -r -d '' manifest && IFS= read -r -d '' lock; do
  found=true
  [ -f "$lock" ] || { echo "FAIL: $manifest requires $lock" >&2; exit 1; }
  git ls-files --error-unmatch "$lock" >/dev/null 2>&1 || { echo "FAIL: $lock exists but is not tracked" >&2; exit 1; }
  case "|$verified|" in *"|$lock|"*) continue ;; esac
  verified="$verified|$lock"
  dir=$(dirname "$lock")
  command -v uv >/dev/null 2>&1 || { echo "FAIL: uv is required to verify $lock" >&2; exit 1; }
  if ! (cd "$dir" && uv lock --check >/dev/null 2>&1); then
    echo "FAIL: $lock is out of sync. run: cd $dir && uv lock" >&2
    exit 1
  fi
done < "$map_file"
if [ "$found" = false ]; then
  echo 'no tracked pyproject.toml found (ok)'
else
  echo 'python lockfiles are present and synchronized'
fi
