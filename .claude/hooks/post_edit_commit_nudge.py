#!/usr/bin/env python3
# ---
# name: post-edit-commit-nudge
# description: nudges to commit based on time since last commit and uncommitted file count
# event: after-file-write
# can_deny: false
# ---
"""
PostToolUse hook for Edit / Write / MultiEdit / NotebookEdit.

Two independent triggers, either fires the nudge:

  1. TIME: >15 minutes since the last commit while files are uncommitted.
     Measures actual elapsed work time — catches the "editing for an hour
     without committing" failure mode regardless of how many files changed.

  2. FILE COUNT: >=10 uncommitted files. Safety net for scope creep —
     catches the agent adding "one more thing" across many files even if
     it committed recently.

Aligned with git-discipline.md: "the #1 failure mode for an agent is
editing 15 files across an hour of work and then asking the user should
i commit?"

The time trigger is the primary signal (measures what we actually care
about: uncheckpointed work duration). The file count is a backstop.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time

TIME_THRESHOLD_MINUTES = 15
FILE_THRESHOLD = 10


def seconds_since_last_commit() -> float | None:
    """Seconds since the most recent commit, or None if no commits exist."""
    try:
        result = subprocess.run(
            ["git", "log", "-1", "--format=%ct"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode != 0 or not result.stdout.strip():
            return None
        commit_ts = int(result.stdout.strip())
        return time.time() - commit_ts
    except Exception:
        return None


def count_uncommitted_files() -> int:
    """Count files with uncommitted modifications (staged + unstaged + untracked)."""
    try:
        result = subprocess.run(
            ["git", "diff", "--name-only", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode != 0:
            result = subprocess.run(
                ["git", "diff", "--name-only"],
                capture_output=True,
                text=True,
                timeout=5,
            )
        lines = [l for l in result.stdout.strip().split("\n") if l]

        untracked = subprocess.run(
            ["git", "ls-files", "--others", "--exclude-standard"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        untracked_lines = [l for l in untracked.stdout.strip().split("\n") if l]

        return len(lines) + len(untracked_lines)
    except Exception:
        return 0


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)

    tool_name = data.get("tool_name", "")
    if tool_name not in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        sys.exit(0)

    file_count = count_uncommitted_files()
    if file_count == 0:
        sys.exit(0)

    elapsed = seconds_since_last_commit()
    elapsed_minutes = (elapsed / 60) if elapsed is not None else None

    time_triggered = (
        elapsed_minutes is not None
        and elapsed_minutes >= TIME_THRESHOLD_MINUTES
    )
    file_triggered = file_count >= FILE_THRESHOLD

    if not time_triggered and not file_triggered:
        sys.exit(0)

    parts = []
    if time_triggered:
        mins = int(elapsed_minutes)
        parts.append(f"{mins} minutes since last commit with {file_count} uncommitted files")
    if file_triggered:
        parts.append(f"{file_count} files modified since last commit")

    reason = " and ".join(parts)

    context = (
        f"{reason}. git-discipline.md: \"the #1 failure mode for an agent "
        "is editing 15 files across an hour of work.\" commit the current "
        "logical unit before continuing — use `checkpoint:` prefix if mid-work."
    )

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
