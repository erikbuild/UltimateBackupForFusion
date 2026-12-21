#!/usr/bin/env python3
# ---
# name: post-edit-docker-checklist
# description: reminds about commonly-forgotten docker items after editing Dockerfiles or compose files
# event: after-file-write
# can_deny: false
# ---
"""
PostToolUse hook for Edit / Write / MultiEdit / NotebookEdit.

When the edited file is a Dockerfile, docker-compose YAML, or anything
under docker/, surfaces the items that beta testing showed agents
consistently forget — even when the full docker-services skill is loaded:

  1. .dockerignore (must exclude .git, node_modules, *.env, dist, coverage)
  2. volume permission test (docker exec touch+rm inside the mount)
  3. non-root USER in the Dockerfile
  4. security_opt, cap_drop, healthcheck, resource limits in compose

For Dockerfiles, also runs hadolint if available — 100+ rules from the
CIS Docker Benchmark, catches issues the checklist can't (pinning,
deprecated instructions, shell form vs exec form).

Research: "block, don't warn" is the consensus for AI agents (Fleek 2026,
dev.to/98lenvi). PostToolUse can't block, but injecting specific rule
violations into context is the next best thing — the agent sees concrete
findings, not a vague reminder.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys

DOCKER_PATH_RE = re.compile(
    r"(Dockerfile|docker-compose.*\.ya?ml|compose\.ya?ml|\.dockerignore|docker/)",
    re.IGNORECASE,
)

MIGRATION_PATH_RE = re.compile(
    r"(migrations?/|db/migrate/|alembic/versions/|drizzle/|supabase/migrations/)",
    re.IGNORECASE,
)


def run_hadolint(file_path: str) -> str | None:
    """Run hadolint on a Dockerfile if available. Returns findings or None."""
    if not shutil.which("hadolint"):
        return None
    if not os.path.isfile(file_path):
        return None
    try:
        result = subprocess.run(
            ["hadolint", "--format", "tty", file_path],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.stdout.strip():
            lines = result.stdout.strip().split("\n")
            if len(lines) > 5:
                lines = lines[:5] + [f"... and {len(lines) - 5} more"]
            return "hadolint findings: " + "; ".join(lines)
    except Exception:
        pass
    return None


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)

    tool_name = data.get("tool_name", "")
    if tool_name not in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        sys.exit(0)

    tool_input = data.get("tool_input") or {}
    file_path = tool_input.get("file_path", "")

    is_docker = DOCKER_PATH_RE.search(file_path)
    is_migration = MIGRATION_PATH_RE.search(file_path)

    if not is_docker and not is_migration:
        sys.exit(0)

    basename = os.path.basename(file_path).lower()
    reminders = []

    if "dockerfile" in basename:
        hadolint_output = run_hadolint(file_path)
        if hadolint_output:
            reminders.append(hadolint_output)
        reminders.append(
            "Dockerfile edited — verify: (1) non-root USER directive present, "
            "(2) .dockerignore excludes .git, node_modules, *.env, dist, coverage, "
            "(3) image tag is pinned (no :latest)"
        )
    elif basename.endswith((".yml", ".yaml")) and (
        "compose" in basename or "compose" in file_path.lower()
    ):
        reminders.append(
            "compose file edited — verify: (1) security_opt: [no-new-privileges:true], "
            "(2) cap_drop: [ALL], (3) healthcheck present, (4) resource limits set, "
            "(5) logging block with max-size/max-file"
        )

    if "docker/" in file_path.replace("\\", "/"):
        reminders.append(
            "docker/ path edited — if you added or changed a volume mount, "
            "you MUST test permissions: `docker exec <c> sh -c "
            "'touch /data/perm-test && rm /data/perm-test'` — "
            "do not skip this or chmod 777"
        )

    if is_migration and basename.endswith(".sql"):
        reminders.append(
            "migration file written — before running: (1) verify a database "
            "backup or PITR checkpoint exists, (2) test the migration on a "
            "copy first, (3) confirm rollback is possible — DROP COLUMN and "
            "data-type narrows are irreversible. destructive DDL on large "
            "tables can lock for minutes in production"
        )

    if not reminders:
        sys.exit(0)

    context = " | ".join(reminders)

    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PostToolUse",
                    "additionalContext": context,
                }
            },
            separators=(",", ":"),
        )
    )


if __name__ == "__main__":
    main()
