#!/usr/bin/env bash
# warns when a scanner pin in .erikbuild/scanner-pins.txt was last reviewed more than
# 180 days ago. a missing or malformed table fails, since it would silence the warning.
set -euo pipefail

python3 - <<'PY'
import sys
from datetime import date

TABLE = ".erikbuild/scanner-pins.txt"
REVIEW_DAYS = 180


def fail(message):
    print(f"FAIL: {message}")
    sys.exit(1)


try:
    with open(TABLE, encoding="utf-8") as handle:
        lines = handle.read().splitlines()
except FileNotFoundError:
    fail(f"no {TABLE} (run from the repo root; the table ships with the kit)")
except (OSError, UnicodeError) as error:
    fail(f"cannot read {TABLE}: {error}")

today = date.today()
pins = []
for number, line in enumerate(lines, start=1):
    fields = line.split()
    if not fields or fields[0].startswith("#"):
        continue
    if len(fields) != 4:
        fail(f"{TABLE} line {number}: expected 'name version released reviewed', got {line.strip()!r}")
    name, version, released_text, reviewed_text = fields
    try:
        released = date.fromisoformat(released_text)
        reviewed = date.fromisoformat(reviewed_text)
    except ValueError as error:
        fail(f"{TABLE} line {number}: invalid date in {line.strip()!r}: {error}")
    if not released <= reviewed <= today:
        fail(f"{TABLE} line {number}: dates must run released <= reviewed <= today ({today}), got released {released}, reviewed {reviewed}")
    pins.append((name, version, released, reviewed))

if not pins:
    fail(f"{TABLE} lists no pins")

stale = [pin for pin in pins if (today - pin[3]).days > REVIEW_DAYS]
for name, version, released, reviewed in stale:
    print(
        f"WARN: {name} {version} last reviewed {reviewed} ({(today - reviewed).days} days ago), released {released}; "
        f"check upstream releases and advisories, then bump the pin or record the review date in the kit's {TABLE}"
    )
if not stale:
    print(f"scanner pins reviewed within {REVIEW_DAYS} days")
PY
